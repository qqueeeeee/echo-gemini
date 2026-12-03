"""Gemini Live client for the upstream hassmic Wyoming satellite."""

import asyncio
import json

from gemini_live import Reconnect
from websockets.exceptions import ConnectionClosed


PCM_IN = {"rate": 16000, "width": 2, "channels": 1}
PCM_OUT = {"rate": 24000, "width": 2, "channels": 1}
PACKET_BYTES = 960  # 20 ms of 24 kHz PCM
PLAYBACK_TAIL = 0.30
PLAYBACK_LEAD = 0.06


class Wyoming:
    def __init__(self, reader, writer):
        self.reader = reader
        self.writer = writer

    async def read(self):
        line = await self.reader.readline()
        if not line:
            raise EOFError("hassmic disconnected")
        if len(line) > 8192:
            raise ValueError("Oversized Wyoming header")
        header = json.loads(line)
        data_size = header.get("data_length", 0)
        payload_size = header.get("payload_length", 0)
        if (type(data_size) is not int or type(payload_size) is not int
                or not 0 <= data_size < 8192 - len(line)
                or not 0 <= payload_size <= 1 << 20):
            raise ValueError("Invalid Wyoming frame length")
        data = json.loads(await self.reader.readexactly(data_size)) if data_size else {}
        payload = await self.reader.readexactly(payload_size)
        return header["type"], data, payload

    async def send(self, kind, data=None, payload=b""):
        header = {"type": kind, "version": "1.5.4"}
        body = json.dumps(data, separators=(",", ":")).encode() if data else b""
        if body:
            header["data_length"] = len(body)
        if payload:
            header["payload_length"] = len(payload)
        self.writer.write(json.dumps(header).encode() + b"\n" + body + payload)
        await asyncio.wait_for(self.writer.drain(), timeout=3)


class Playback:
    def __init__(self, peer):
        self.peer = peer
        self.queue = asyncio.Queue(maxsize=128)
        self.epoch = 0
        self.active = False
        self.input_hold_until = 0.0
        self.lock = asyncio.Lock()

    def submit(self, data):
        try:
            self.queue.put_nowait((self.epoch, data))
        except asyncio.QueueFull as error:
            raise Reconnect("Playback exceeded the bounded audio buffer") from error

    async def interrupt(self):
        async with self.lock:
            self.epoch += 1
            while not self.queue.empty():
                self.queue.get_nowait()
            await self.end()

    async def end(self):
        if self.active:
            self.active = False
            self.input_hold_until = asyncio.get_running_loop().time() + PLAYBACK_TAIL
            await self.peer.send("audio-stop")

    def hold_input(self):
        return self.active or asyncio.get_running_loop().time() < self.input_hold_until

    async def run(self):
        loop = asyncio.get_running_loop()
        scheduled = loop.time()
        while True:
            epoch, data = await self.queue.get()
            if data is None:
                if self.active:
                    await asyncio.sleep(max(0, scheduled + PLAYBACK_LEAD - loop.time()))
                async with self.lock:
                    if epoch == self.epoch:
                        await self.end()
                continue
            if len(data) % 2:
                raise ValueError("Unaligned Gemini PCM")
            for offset in range(0, len(data), PACKET_BYTES):
                # Keep the server queue short even if Gemini generates faster than real time.
                await asyncio.sleep(max(0, scheduled - loop.time()))
                async with self.lock:
                    if epoch != self.epoch:
                        scheduled = loop.time()
                        break
                    if not self.active:
                        self.active = True
                        await self.peer.send("audio-start", PCM_OUT)
                        scheduled = loop.time() - PLAYBACK_LEAD
                    packet = data[offset:offset + PACKET_BYTES]
                    await self.peer.send("audio-chunk", PCM_OUT, packet)
                # Keep a small lead and carry forward the PCM clock, not Windows wakeup jitter.
                scheduled = max(loop.time() - PLAYBACK_LEAD, scheduled) + len(packet) / 48000


async def satellite_to_live(peer, session, provider, playback, duplex):
    while True:
        kind, data, payload = await peer.read()
        if kind == "run-pipeline":
            if data.get("start_stage") == "wake":
                await peer.send("detection", {"name": "manual"})
        elif kind == "audio-chunk" and payload:
            if any(data.get(key) != value for key, value in PCM_IN.items()) or len(payload) % 2:
                raise ValueError("Expected 16 kHz mono PCM16 from hassmic")
            if not duplex and playback.hold_input():
                continue
            await session.send_realtime_input(
                audio=provider.types.Blob(data=payload, mime_type="audio/pcm;rate=16000")
            )


async def live_to_satellite(session, provider, playback):
    while True:
        received = False
        async for message in session.receive():
            received = True
            update = message.session_resumption_update
            if update and update.resumable and update.new_handle:
                provider.handle = update.new_handle
            if message.go_away:
                raise Reconnect("Live session is rotating")
            content = message.server_content
            if not content:
                continue
            if content.interrupted:
                print("Gemini interrupted the current reply.")
                await playback.interrupt()
                continue
            for label, transcript in (
                ("You", content.input_transcription),
                ("Assistant", content.output_transcription),
            ):
                if transcript and transcript.text:
                    print(f"{label}: {transcript.text}")
            if content.model_turn:
                for part in content.model_turn.parts or []:
                    audio = part.inline_data
                    if audio and audio.data and (audio.mime_type or "").startswith("audio/pcm"):
                        playback.submit(audio.data)
            if content.turn_complete:
                playback.submit(None)
        if not received:
            raise Reconnect("Live session closed")


async def run_wyoming_session(provider, session, reader, writer, *, duplex):
    peer = Wyoming(reader, writer)
    playback = Playback(peer)
    await peer.send("run-satellite")
    print("Gemini Live and hassmic connected. Ctrl+C stops the conversation.")
    tasks = {
        asyncio.create_task(satellite_to_live(peer, session, provider, playback, duplex)),
        asyncio.create_task(live_to_satellite(session, provider, playback)),
        asyncio.create_task(playback.run()),
    }
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        try:
            await playback.interrupt()
            await peer.send("pause-satellite")
        except (OSError, TimeoutError):
            pass


async def converse_wyoming(provider, port, *, duplex=False):
    for attempt in range(5):
        writer = None
        try:
            async with provider.connect() as session:
                reader, writer = await asyncio.open_connection("127.0.0.1", port)
                await run_wyoming_session(provider, session, reader, writer, duplex=duplex)
        except (OSError, EOFError, TimeoutError, Reconnect):
            if attempt == 4:
                raise RuntimeError("Wyoming or Gemini Live did not reconnect") from None
            print(f"Connection lost. Retrying in {2 ** attempt}s.")
        except ConnectionClosed as error:
            if attempt == 4 or (error.rcvd and error.rcvd.code not in {1000, 1001, 1011, 1012}):
                raise
            print(f"Live connection closed. Retrying in {2 ** attempt}s.")
        finally:
            if writer:
                writer.close()
                try:
                    await writer.wait_closed()
                except OSError:
                    pass
        await asyncio.sleep(2 ** attempt)
