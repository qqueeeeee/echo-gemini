"""Gemini Developer API Live adapter."""

import asyncio
import os


class Reconnect(Exception):
    pass


class GeminiLive:
    def __init__(self, key, model, voice, instruction):
        from google import genai
        from google.genai import types

        self.client = genai.Client(api_key=key, vertexai=False)
        self.types = types
        self.model = model
        self.voice = voice
        self.instruction = instruction
        self.handle = None

    @classmethod
    def from_environment(cls):
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise ValueError("Set GEMINI_API_KEY in .env or the environment")
        name = os.getenv("ASSISTANT_NAME", "Gemini Echo")
        language = os.getenv("ASSISTANT_LANGUAGE", "English")
        instruction = os.getenv(
            "ASSISTANT_INSTRUCTION",
            f"You are {name}, a friendly conversational voice assistant. "
            f"Speak {language} by default and keep spoken answers concise.",
        )
        return cls(key, os.getenv("GEMINI_MODEL", "gemini-3.1-flash-live-preview"),
                   os.getenv("GEMINI_VOICE", "Kore"), instruction)

    def connect(self):
        config = {
            "response_modalities": ["AUDIO"],
            "system_instruction": self.instruction,
            "speech_config": {
                "voice_config": {"prebuilt_voice_config": {"voice_name": self.voice}}
            },
            "input_audio_transcription": {},
            "output_audio_transcription": {},
            "session_resumption": {"handle": self.handle},
            "context_window_compression": {"sliding_window": {}},
        }
        return self.client.aio.live.connect(model=self.model, config=config)

    async def send_audio(self, session, bridge):
        while True:
            data = await bridge.capture.get()
            if not bridge.playing:
                await session.send_realtime_input(
                    audio=self.types.Blob(data=data, mime_type="audio/pcm;rate=16000")
                )

    async def receive_audio(self, session, bridge):
        while True:
            received = False
            async for message in session.receive():
                received = True
                update = message.session_resumption_update
                if update and update.resumable and update.new_handle:
                    self.handle = update.new_handle
                if message.go_away:
                    raise Reconnect("Live session is rotating")
                content = message.server_content
                if not content:
                    continue
                for label, transcript in (
                    ("You", content.input_transcription),
                    ("Assistant", content.output_transcription),
                ):
                    if transcript and transcript.text:
                        print(f"{label}: {transcript.text}")
                if content.interrupted:
                    await bridge.flush()
                elif content.model_turn:
                    for part in content.model_turn.parts or []:
                        audio = part.inline_data
                        if audio and audio.mime_type.startswith("audio/pcm") and audio.data:
                            await bridge.play(audio.data)
                if content.turn_complete:
                    # Let the device finish its final playback period before reopening capture.
                    await asyncio.sleep(0.15)
                    bridge.playing = False
            if not received:
                raise Reconnect("Live session closed")
