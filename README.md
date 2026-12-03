# Gemini Echo

Gemini Echo turns a rooted second-generation Echo Dot into a Gemini Live speaker over USB. The host can run macOS, Linux, or Windows. Echo Dot Assist's `hassmic` handles the Echo's audio, and your API key stays on the host. [Upstream integration and test results](docs/upstream.md)

## Run on your laptop

Run the setup command for your host to install missing Python, Git, and ADB. If Git isn't installed yet, sign in to GitHub in your browser and use **Code → Download ZIP**, then extract it and open the extracted folder.

| Host | One-time setup | Run |
| --- | --- | --- |
| macOS | `sh ./setup-macos.sh` | `sh ./run-macos.sh` |
| Linux | `sh ./setup-linux.sh` | `sh ./run-linux.sh` |
| Windows PowerShell | `powershell -NoProfile -ExecutionPolicy Bypass -File ./setup-windows.ps1` | `powershell -NoProfile -ExecutionPolicy Bypass -File ./run-windows.ps1` |

Windows uses Winget for Python and Git and puts a missing ADB in `.tools/platform-tools`. macOS uses Homebrew and may prompt to install Apple's command-line tools. Linux supports APT, DNF, and Pacman. System package installs may ask for administrator permission. The run scripts pick up the tools without requiring you to edit PATH. [Winget](https://learn.microsoft.com/windows/package-manager/winget/install) · [Homebrew](https://brew.sh/) · [Android Platform-Tools](https://developer.android.com/tools/releases/platform-tools)

Plug the rooted Echo into the laptop with a USB data cable. The laptop needs internet access. On Linux, USB device permissions are configured by the distribution.

On the first run the launcher installs the Python dependencies and downloads the signed Biscuit binaries. It prompts privately for your Gemini API key if it isn't already set in the environment or a local `.env`. A key entered at the prompt is used for that session only. Make a copy of `.env.example` as `.env` for local configuration if you prefer. [Google Live API](https://aistudio.google.com/docs/live-api/capabilities)

Once the launcher reports that Gemini Live and hassmic are connected, speak into the Echo. Wait for the reply to finish before speaking again. Press **Ctrl+C** to stop. The launcher checks Gemini before pausing Alexa and restores Alexa when the session ends. The Echo-side watchdog also restores it if the laptop stops sending heartbeats.

If multiple devices are connected, pass `--serial YOUR_SERIAL` on macOS or Linux, or `-Serial YOUR_SERIAL` on Windows. For a USB handshake test without a Gemini session, pass `--verify-only` or `-VerifyOnly`, respectively.

## Developer checks on Windows

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup.ps1
notepad .env
.\.venv\Scripts\python.exe main.py --check-live
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The Live check opens a session without sending audio. Model, voice, assistant name, language, and optional `ASSISTANT_INSTRUCTION` are configurable. The sample model is `gemini-3.1-flash-live-preview`. Check model access and limits for your Google project if the handshake fails. The project never switches models automatically. [Google pricing](https://aistudio.google.com/docs/pricing#gemini-3.8-live)

Fetch the upstream source and signed release binaries on Windows.

```powershell
git clone --depth 1 --branch v2026.12.03.000000-beta https://github.com/Gamer92000/echo-dot-assist.git upstream/echo-dot-assist
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/fetch-upstream.ps1
```

## Use it at the office

Bring the Echo and a USB data cable. Run the launcher on the laptop and keep it running while you use Gemini. Only the laptop needs to join the office network in USB mode.

The power-only design uses an always-on home PC, office PC, or SSH server. The Echo-side network tunnel has passed a device test with synthetic audio-path data. Real Wi-Fi deployment and persistent startup still need verification. [Remote host setup](docs/remote.md) · [Firmware and trial results](docs/upstream.md)
