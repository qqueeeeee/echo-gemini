"""Run Gemini Echo over USB with stock-service cleanup."""

import argparse
import asyncio
from collections import deque
from pathlib import Path
import subprocess
import tempfile
from threading import Thread
import uuid

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "native/build/upstream/v2026.12.03.000000-beta"
PORT = 39167

DEVICE_SESSION = """#!/system/bin/sh
set -e
dir=${0%/*}
port=$1
lock=/data/local/tmp/gemini-echo-session.lock
locked=0
firewall=0
restore=0
daemon=
cleanup() {
    if [ -n "$daemon" ]; then
        kill "$daemon" 2>/dev/null || :
        for attempt in 1 2 3 4 5 6 7 8 9 10; do
            kill -0 "$daemon" 2>/dev/null || break
            sleep 0.2
        done
        kill -KILL "$daemon" 2>/dev/null || :
        wait "$daemon" 2>/dev/null || :
    fi
    if [ "$restore" = 1 ]; then start puffin || echo "Puffin restart failed" >&2; fi
    if [ "$firewall" = 1 ]; then
        iptables -D INPUT ! -i lo -p tcp --dport "$port" -j DROP ||
            echo "Temporary firewall rule removal failed" >&2
    fi
    if [ "$locked" = 1 ]; then rmdir "$lock" || :; fi
    rm -rf "$dir"
}
trap cleanup EXIT
trap 'exit 0' HUP INT TERM
mkdir "$lock"
locked=1
test "$(getprop init.svc.puffin)" = running
iptables -I INPUT 1 ! -i lo -p tcp --dport "$port" -j DROP
firewall=1
iptables -C INPUT ! -i lo -p tcp --dport "$port" -j DROP
restore=1
stop puffin
for i in 1 2 3 4 5; do
    if [ "$(getprop init.svc.puffin)" = stopped ]; then break; fi
    sleep 0.2
done
test "$(getprop init.svc.puffin)" = stopped
export HASSMIC_STATE="$dir/state"
cd "$dir"
"$dir/runas" puffin aipc,audio,system,inet,shell,input "$dir/hassmic" \
    -P wyoming -p "$port" -D -w remote -n "Gemini Echo" -E -L -V -B -W 0 -z 0 -o 0 -a 0 -i 0 </dev/null &
daemon=$!
while kill -0 "$daemon" 2>/dev/null && read -r -t 8 heartbeat; do
    test "$heartbeat" = ping || break
done
"""


async def session(port, duplex, verify_only):
    from gemini_live import GeminiLive
    from wyoming_bridge import Wyoming, converse_wyoming

    for _ in range(20):
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            try:
                peer = Wyoming(reader, writer)
                await peer.send("describe")
                event, _, _ = await asyncio.wait_for(peer.read(), 0.5)
                if event == "info":
                    break
            finally:
                writer.close()
                await writer.wait_closed()
        except (OSError, EOFError, TimeoutError):
            pass
        await asyncio.sleep(0.2)
    else:
        raise RuntimeError("hassmic did not answer its Wyoming describe request")
    print("Wyoming handshake verified.", flush=True)
    if not verify_only:
        provider = GeminiLive.from_environment()
        async with provider.client.aio:
            await converse_wyoming(provider, port, duplex=duplex)


async def heartbeat(process):
    while True:
        try:
            process.stdin.write(b"ping\n")
            process.stdin.flush()
        except OSError as error:
            raise RuntimeError("USB connection to the Echo closed") from error
        await asyncio.sleep(2)


async def run_session(port, duplex, verify_only, process):
    tasks = {
        asyncio.create_task(session(port, duplex, verify_only)),
        asyncio.create_task(heartbeat(process)),
    }
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def check_live():
    from gemini_live import GeminiLive

    provider = GeminiLive.from_environment()
    async with provider.client.aio, asyncio.timeout(15), provider.connect():
        print("Gemini Live check passed.")


def launch(serial, duplex, verify_only):
    adb = ["adb", "-s", serial]
    remote = "/data/local/tmp/ge-trial-" + uuid.uuid4().hex

    def command(*args, **kwargs):
        return subprocess.run(adb + list(args), timeout=10, check=True, **kwargs)

    device = command("shell", "getprop", "ro.product.device", capture_output=True, text=True)
    if device.stdout.strip() != "biscuit_puffin":
        raise SystemExit("Expected the Biscuit Echo Dot")
    if not all((BIN / name).is_file() for name in ("hassmic", "runas")):
        raise SystemExit("Run scripts/fetch-upstream.ps1 first")
    if not verify_only:
        asyncio.run(check_live())
    port = None
    device_process = None
    device_log = deque(maxlen=15)
    command("shell", "mkdir", remote)
    try:
        with tempfile.TemporaryDirectory() as temporary:
            script = Path(temporary) / "trial.sh"
            script.write_text(DEVICE_SESSION, newline="\n")
            for path in (script, BIN / "hassmic", BIN / "runas"):
                command("push", str(path), f"{remote}/{path.name}")
            command("shell", "chmod", "755", remote, f"{remote}/runas", f"{remote}/hassmic")
            command("shell", "mkdir", f"{remote}/state")
            command("shell", "chown", "5100:2901", f"{remote}/state")
            port = command("forward", "tcp:0", f"tcp:{PORT}", capture_output=True,
                           text=True).stdout.strip()
            if not port.isdigit():
                raise RuntimeError("ADB did not return a forwarded port")
            device_process = subprocess.Popen(
                adb + ["shell", "-T", "sh", f"{remote}/trial.sh", str(PORT)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            Thread(target=device_log.extend,
                   args=(iter(device_process.stdout.readline, b""),), daemon=True).start()
            asyncio.run(run_session(int(port), duplex, verify_only, device_process))
    except Exception:
        for line in tuple(device_log):
            print(line.decode(errors="replace").rstrip())
        raise
    finally:
        if device_process:
            try:
                device_process.stdin.close()
            except OSError:
                pass
            device_process.wait(timeout=13)
        if port and port.isdigit():
            subprocess.run(adb + ["forward", "--remove", f"tcp:{port}"], timeout=5)
        if not device_process:
            command("shell", "rm", "-rf", remote)
        status = subprocess.run(adb + ["shell", "getprop", "init.svc.puffin"],
                                capture_output=True, text=True, timeout=5)
        if status.returncode:
            print("USB disconnected. The Echo-side watchdog handles cleanup.")
        elif status.stdout.strip() == "running":
            print("Alexa is running.")
        else:
            print("Alexa restoration is pending.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("serial")
    parser.add_argument("--duplex", action="store_true")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    try:
        launch(args.serial, args.duplex, args.verify_only)
    except KeyboardInterrupt:
        pass
