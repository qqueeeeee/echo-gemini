"""Bounded PCM framing for a loopback USB audio bridge."""

import asyncio
import struct


HEADER = struct.Struct("!BI")
MIC, SPEAKER, FLUSH, ACK = range(1, 5)


class AudioBridge:
    def __init__(self, reader, writer):
        self.reader = reader
        self.writer = writer
        self.capture = asyncio.Queue(maxsize=10)
        self.playing = False
        self.ack = asyncio.Event()

    async def read(self):
        while True:
            kind, length = HEADER.unpack(await self.reader.readexactly(HEADER.size))
            if kind == ACK and length == 0:
                self.ack.set()
                continue
            if kind != MIC or length != 640:
                raise ValueError("Invalid microphone frame")
            frame = await self.reader.readexactly(length)
            if self.playing:
                continue
            if self.capture.full():
                self.capture.get_nowait()
            self.capture.put_nowait(frame)

    async def send(self, kind, data=b""):
        self.writer.write(HEADER.pack(kind, len(data)) + data)
        await asyncio.wait_for(self.writer.drain(), 3)

    async def play(self, data):
        if len(data) % 2:
            raise ValueError("Unaligned PCM output")
        self.playing = True
        while not self.capture.empty():
            self.capture.get_nowait()
        # Pace writes through bridge acknowledgments to bound device buffering.
        for offset in range(0, len(data), 960):
            self.ack.clear()
            await self.send(SPEAKER, data[offset:offset + 960])
            await asyncio.wait_for(self.ack.wait(), 3)

    async def flush(self):
        await self.send(FLUSH)
        self.playing = False
