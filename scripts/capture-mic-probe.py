import argparse
from pathlib import Path
import struct
import subprocess
import uuid
import wave


def capture(serial):
    adb = ["adb", "-s", serial]
    remote = "/data/local/tmp/ge-mic-" + uuid.uuid4().hex
    executable = Path(__file__).resolve().parents[1] / "native/build/gemini-echo-mic-probe"
    try:
        subprocess.run(adb + ["push", str(executable), remote], check=True, timeout=10)
        subprocess.run(adb + ["shell", "chmod", "700", remote], check=True, timeout=5)
        # Keep native mixer diagnostics off the PCM channel.
        result = subprocess.run(
            adb + ["shell", "-T", f"timeout -k 1 8 {remote} --capture-hfp 3>&1 1>&2"],
            capture_output=True, timeout=12,
        )
        print(result.stderr.decode(errors="replace").strip())
        _, start, framed = result.stdout.partition(b"GEMINI_ECHO_PCM_BEGIN")
        encoded, end, _ = framed.partition(b"GEMINI_ECHO_PCM_END")
        try:
            pcm = bytes.fromhex(encoded.decode("ascii")) if start and end else b""
        except (UnicodeDecodeError, ValueError):
            pcm = b""
        if result.returncode or len(pcm) != 64000:
            raise SystemExit(
                f"Capture failed: exit {result.returncode}, {len(result.stdout)} bytes. "
                "No WAV saved."
            )
        output = executable.parents[2] / f"echo-mic-test-{uuid.uuid4().hex[:8]}.wav"
        with wave.open(str(output), "wb") as stream:
            stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            stream.writeframes(pcm)
        samples = [value for (value,) in struct.iter_unpack("<h", pcm)]
        rms = (sum(value * value for value in samples) / len(samples)) ** 0.5
        print(f"Saved {output}. Peak {max(map(abs, samples))}, RMS {rms:.1f}.")
    finally:
        subprocess.run(adb + ["shell", "rm", "-f", remote], check=True, timeout=6)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Capture a two-second local Echo mic sample")
    parser.add_argument("serial")
    capture(parser.parse_args().serial)
