import argparse
import asyncio
import math
import struct
import wave
from websockets.exceptions import ConnectionClosed

from audio_bridge import AudioBridge
from gemini_live import GeminiLive, Reconnect
from wyoming_bridge import converse_wyoming


async def converse(provider, port):
    for attempt in range(5):
        writer = None
        tasks = set()
        try:
            async with provider.connect() as session:
                reader, writer = await asyncio.open_connection("127.0.0.1", port)
                writer.write(b"\x03")
                await writer.drain()
                bridge = AudioBridge(reader, writer)
                print("Connected. Speak into the Echo. Ctrl+C stops the session.")
                tasks = {
                    asyncio.create_task(bridge.read()),
                    asyncio.create_task(provider.send_audio(session, bridge)),
                    asyncio.create_task(provider.receive_audio(session, bridge)),
                }
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
                raise Reconnect("Audio session ended")
        except (OSError, EOFError, TimeoutError, Reconnect) as error:
            if attempt == 4:
                raise RuntimeError("Audio or Live connection did not recover") from error
            print(f"Connection lost. Retrying in {2 ** attempt}s.")
        except ConnectionClosed as error:
            if attempt == 4 or (error.rcvd and error.rcvd.code not in {1000, 1001, 1011, 1012}):
                raise
            print(f"Live connection closed. Retrying in {2 ** attempt}s.")
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if writer is not None:
                writer.close()
                try:
                    await writer.wait_closed()
                except OSError:
                    pass
        await asyncio.sleep(2 ** attempt)


async def run(args):
    if args.probe:
        await probe_audio(args.port, args.probe)
        return
    provider = GeminiLive.from_environment()
    async with provider.client.aio:
        if args.check_live:
            async with asyncio.timeout(20), provider.connect():
                print(f"Live authentication and session setup succeeded for {provider.model}.")
        elif args.wyoming_port is not None:
            await converse_wyoming(provider, args.wyoming_port, duplex=args.duplex)
        else:
            await converse(provider, args.port)


async def probe_audio(port, mode):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    bridge = AudioBridge(reader, writer)
    writer.write(b"\x02" if mode == "speaker" else b"\x01")
    reader_task = asyncio.create_task(bridge.read())
    try:
        if mode == "speaker":
            tone = b"".join(
                struct.pack("<h", int(2500 * math.sin(2 * math.pi * 440 * i / 24000)))
                for i in range(12000)
            )
            await bridge.play(tone)
            await asyncio.sleep(0.5)
            print("Sent a short test tone. Confirm you heard it on the Echo.")
        else:
            frames = []
            async with asyncio.timeout(8):
                for _ in range(100):
                    frames.append(await bridge.capture.get())
            with wave.open("echo-mic-test.wav", "wb") as recording:
                recording.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                recording.writeframes(b"".join(frames))
            print("Saved two seconds to echo-mic-test.wav on this PC.")
    finally:
        reader_task.cancel()
        await asyncio.gather(reader_task, return_exceptions=True)
        writer.close()
        await writer.wait_closed()


def main():
    from dotenv import load_dotenv
    from google.genai.errors import APIError

    parser = argparse.ArgumentParser(description="Gemini Echo")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check-live", action="store_true")
    mode.add_argument("--port", type=int, help="Local forwarded USB audio bridge port")
    mode.add_argument("--wyoming-port", type=int, help="Local forwarded hassmic Wyoming port")
    parser.add_argument("--probe", choices=("speaker", "microphone"))
    parser.add_argument("--duplex", action="store_true", help="Allow microphone upload during Wyoming playback")
    args = parser.parse_args()
    if args.probe and args.port is None:
        parser.error("--probe requires --port")
    if args.duplex and args.wyoming_port is None:
        parser.error("--duplex requires --wyoming-port")
    load_dotenv()
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        return
    except APIError as error:
        parser.exit(1, f"Gemini API error {error.code}. Check model, key and quota.\n")
    except ConnectionClosed as error:
        code = error.rcvd.code if error.rcvd else "unknown"
        parser.exit(1, f"Gemini Live closed ({code}). Check model access and quota.\n")
    except (ValueError, RuntimeError, TimeoutError) as error:
        parser.exit(1, f"{error or 'Operation timed out'}\n")


if __name__ == "__main__":
    main()
