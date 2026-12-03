import asyncio
import unittest
from contextlib import suppress

from audio_bridge import ACK, FLUSH, HEADER, MIC, SPEAKER, AudioBridge


class BridgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_bidirectional_loopback(self):
        finished = asyncio.get_running_loop().create_future()
        pcm = b"\x01\x02" * 320

        async def echo(reader, writer):
            try:
                writer.write(HEADER.pack(MIC, len(pcm)) + pcm)
                for expected in (960, 40):
                    kind, length = HEADER.unpack(await reader.readexactly(HEADER.size))
                    self.assertEqual((kind, length), (SPEAKER, expected))
                    self.assertEqual(await reader.readexactly(length), bytes(length))
                    writer.write(HEADER.pack(MIC, len(pcm)) + pcm + HEADER.pack(ACK, 0))
                    await writer.drain()
                self.assertEqual(
                    HEADER.unpack(await reader.readexactly(HEADER.size)), (FLUSH, 0)
                )
                finished.set_result(None)
            except Exception as error:
                finished.set_exception(error)
            finally:
                writer.close()
                await writer.wait_closed()

        async with await asyncio.start_server(echo, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            bridge = AudioBridge(reader, writer)
            task = asyncio.create_task(bridge.read())
            try:
                self.assertEqual(await asyncio.wait_for(bridge.capture.get(), 1), pcm)
                await bridge.play(bytes(1000))
                self.assertTrue(bridge.capture.empty())
                await bridge.flush()
                self.assertFalse(bridge.playing)
                await asyncio.wait_for(finished, 1)
            finally:
                task.cancel()
                with suppress(asyncio.CancelledError, EOFError):
                    await task
                writer.close()
                await writer.wait_closed()

    async def test_rejects_oversized_frame(self):
        reader = asyncio.StreamReader()
        reader.feed_data(HEADER.pack(MIC, 65535))
        with self.assertRaisesRegex(ValueError, "Invalid microphone frame"):
            await AudioBridge(reader, None).read()
