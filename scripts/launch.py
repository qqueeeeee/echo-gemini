"""Set up the local environment and launch Gemini Echo over USB."""

import argparse
import getpass
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import venv


ROOT = Path(__file__).resolve().parents[1]
TAG = "v2026.12.03.000000-beta"
COMMIT = "5fb0cd5825a2378823e13e1c26e091c117e691e5"
REPOSITORY = "https://github.com/Gamer92000/echo-dot-assist"


def run(*args, **kwargs):
    return subprocess.run(args, cwd=ROOT, check=True, **kwargs)


def find_echo(serial):
    if not shutil.which("adb"):
        raise SystemExit("Install Android SDK Platform-Tools and put adb on PATH.")
    if serial:
        return serial
    result = run("adb", "devices", capture_output=True, text=True)
    devices = [line.split()[0] for line in result.stdout.splitlines()
               if len(line.split()) == 2 and line.split()[1] == "device"]
    if len(devices) != 1:
        raise SystemExit("Connect one authorized Echo via USB, or pass its serial explicitly.")
    return devices[0]


def prepare_python():
    if sys.version_info < (3, 11):
        raise SystemExit("Gemini Echo requires Python 3.11 or newer.")
    environment = ROOT / ".venv"
    executable = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not executable.is_file():
        print("Creating the Python environment.", flush=True)
        venv.EnvBuilder(with_pip=True).create(environment)
    requirements = ROOT / "requirements.txt"
    fingerprint = hashlib.sha256(requirements.read_bytes()).hexdigest()
    marker = environment / "gemini-echo-requirements"
    if not marker.is_file() or marker.read_text().strip() != fingerprint:
        run(executable, "-m", "pip", "install", "-r", requirements)
        marker.write_text(fingerprint + "\n")
    return executable


def prepare_upstream(python):
    target = ROOT / "native/build/upstream" / TAG
    if all((target / name).is_file() for name in ("hassmic", "runas")):
        return
    if not shutil.which("git"):
        raise SystemExit("Install Git to fetch and verify the upstream Echo binaries.")
    upstream = ROOT / "upstream/echo-dot-assist"
    if not upstream.exists():
        upstream.parent.mkdir(parents=True, exist_ok=True)
        run("git", "clone", "--depth", "1", "--branch", TAG, REPOSITORY, upstream,
            env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"})
    revision = run("git", "-C", upstream, "rev-parse", "HEAD", capture_output=True, text=True)
    if revision.stdout.strip() != COMMIT:
        raise SystemExit(f"The upstream checkout must be at {COMMIT}.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        bundle = Path(folder) / "hassmic-biscuit.bundle"
        signature = bundle.with_suffix(".bundle.sig")
        for path in (bundle, signature):
            url = f"{REPOSITORY}/releases/download/{TAG}/{path.name}"
            print(f"Downloading {path.name}.", flush=True)
            with urllib.request.urlopen(url, timeout=30) as response, path.open("wb") as output:
                shutil.copyfileobj(response, output)
        unpacked = Path(folder) / "verified"
        run(python, upstream / "scripts/otatool.py", "install",
            upstream / "keys/release.pub", bundle, signature, unpacked)
        if not all((unpacked / name).is_file() for name in ("hassmic", "runas")):
            raise SystemExit("The signed bundle did not contain the required binaries.")
        if target.exists():
            raise SystemExit(f"An incomplete directory already exists at {target}.")
        unpacked.rename(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    serial = find_echo(args.serial)
    python = prepare_python()
    prepare_upstream(python)
    environment = os.environ.copy()
    if not args.verify_only:
        key_check = run(python, "-c",
                        "import os; from dotenv import load_dotenv; load_dotenv('.env'); "
                        "print(int(bool(os.getenv('GEMINI_API_KEY'))))",
                        capture_output=True, text=True)
        if key_check.stdout.strip() != "1":
            if not sys.stdin.isatty():
                raise SystemExit("Set GEMINI_API_KEY in the environment or a local .env.")
            key = getpass.getpass("Gemini API key (used for this session only): ").strip()
            if not key:
                raise SystemExit("A Gemini API key is required.")
            environment["GEMINI_API_KEY"] = key
    command = [str(python), "-u", "-m", "scripts.echo-session", serial]
    if args.verify_only:
        command.append("--verify-only")
    return subprocess.run(command, cwd=ROOT, env=environment).returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except (OSError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Could not start Gemini Echo: {error}") from None
