import asyncio
import contextlib
import unittest

from wyoming_bridge import PCM_OUT, Playback, Wyoming


class WyomingTests(unittest.IsolatedAsyncioTestCase):
    async def test_wyoming_header_metadata_and_pcm_round_trip(self):
        received = asyncio.get_running_loop().create_future()

        async def satellite(reader, writer):
            peer = Wyoming(reader, writer)
            try:
                received.set_result(await peer.read())
                await peer.send("played")
            finally:
                writer.close()
                await writer.wait_closed()

        async with await asyncio.start_server(satellite, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            peer = Wyoming(reader, writer)
            try:
                await peer.send("audio-chunk", PCM_OUT, b"\x00\n\xff\r")
                self.assertEqual(await received, ("audio-chunk", PCM_OUT, b"\x00\n\xff\r"))
                self.assertEqual(await peer.read(), ("played", {}, b""))
            finally:
                writer.close()
                await writer.wait_closed()

    async def test_interruption_drops_pending_audio_and_closes_reply(self):
        first_packet = asyncio.Event()
        events = []

        class Peer:
            async def send(self, kind, data=None, payload=b""):
                events.append((kind, payload))
                if kind == "audio-chunk":
                    first_packet.set()

        playback = Playback(Peer())
        playback.submit(bytes(9600))
        playback.submit(bytes(9600))
        sender = asyncio.create_task(playback.run())
        try:
            await asyncio.wait_for(first_packet.wait(), 1)
            self.assertTrue(playback.hold_input())
            await playback.interrupt()
            self.assertTrue(playback.hold_input())
            playback.submit(b"\x01\x00" * 480)
            playback.submit(None)
            async with asyncio.timeout(1):
                while len(events) < 6:
                    await asyncio.sleep(0.005)
            first_stop = next(i for i, event in enumerate(events) if event[0] == "audio-stop")
            self.assertGreaterEqual(first_stop, 2)
            self.assertLess(first_stop, 21)
            self.assertEqual(events[first_stop:], [
                ("audio-stop", b""), ("audio-start", b""),
                ("audio-chunk", b"\x01\x00" * 480), ("audio-stop", b""),
            ])
        finally:
            sender.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await sender
