# Echo Dot Assist integration

The local upstream checkout is at commit `5fb0cd5825a2378823e13e1c26e091c117e691e5`. The Biscuit bundle tagged `v2026.12.03.000000-beta` targets that commit. The fetch script verifies its detached signature against the upstream release key before unpacking the prebuilt binaries on Windows. It invokes the upstream tool's local unpack operation and does not deploy a bundle to the Echo.

## Firmware and audio

The adapted compatibility probe uses upstream's `devices/biscuit/probe.md5` and the same stock-file hash checks as `scripts/probe.sh`. It runs directly over serial-specific ADB without uploading the upstream device probe. The Echo reports `biscuit_puffin` and `NS65751`. Upstream pins `NS65741` build 8146.

| Stock component | Result |
| --- | --- |
| `libmixerAPI.so` | Byte-for-byte match by upstream checksum |
| `libasp.so` | Match |
| `bin/mixer` | Match |
| `libpryon.so` | Different |
| `bin/PuffinApp` | Different |

Upstream's `audio_mixer.c` uses `micAsr` for post-AEC, beamformed PCM and `TTS` for playback through the same mixer. The matching stock files, the observed ASR stream conflict, and the separate `micHfp` path all agree with our local tests. Upstream's Biscuit board definition also names the same hardware privacy latch. Pryon changed across firmware versions, so the initial host uses manual activation and upstream remote-wake mode.

The release's `runas`, `mixplay`, and `mixcap` were deployed temporarily under `/data/local/tmp`. The device-side commands were equivalent to:

```sh
runas puffin aipc,audio,shell mixplay -t TTS -r 24000 -c 1 < tone.pcm
runas puffin aipc,audio,shell mixcap -t micHfp -c 1 -s 2 >/dev/null
```

`mixplay` accepted 24,000 bytes and exited before its timeout. The earlier stock-player tone was physically audible. The new TTS tone's audibility was not independently confirmed. `mixcap` produced 64,000 bytes with no change to the stock mixer descriptors. The capture output was discarded. All temporary device files were removed.

## Protocol choice

1. **Use the prebuilt hassmic daemon with Wyoming first.** `proto_wyoming.c` sends 16 kHz mono PCM and accepts raw PCM replies with an explicit sample rate. `main.c` supports `-D` for Wyoming, which keeps microphone streaming during playback. In remote-wake mode the core restarts its pipeline after a completed reply. The Windows client holds the Gemini Live session across those pipeline turns. ESPHome carries microphone PCM, but normal reply handling uses media fetch and stops microphone input. The core ignores `-D` in ESPHome mode.
2. **Extend the Wyoming backend if real interruption is too slow.** Wyoming accepts `audio-stop`, which ends the queued reply. It has no explicit client-side mixer flush event. The Windows adapter paces playback in 20 ms packets and drops all unsent audio immediately when Gemini signals interruption. Hardware may still drain queued audio. If that delay fails the hardware test, add a narrowly scoped flush event that calls the existing hassmic playback controls.
3. **Reuse the audio backend directly only if necessary.** The upstream tools work on this firmware. A standalone backend remains a fallback if the daemon cannot run with acceptable isolation or if keeping stock Alexa active is essential. That path would evaluate upstream's `micHfp` implementation and its voice-call audio routing before adding any hardware code.

Offline tests pass for binary Wyoming framing and host-side playback interruption. `hassmic` uses the same ASR input as PuffinApp. A daemon trial requires the user's approval to pause PuffinApp and restore it afterward. The prebuilt Wyoming listener binds all interfaces and has no peer authentication, so the trial isolates it from the LAN.

## USB hardware trial

With approval, the USB trial paused PuffinApp, blocked non-loopback access to the temporary Wyoming listener, and ran the signed prebuilt daemon with duplex enabled. This trial authenticated with Gemini Live, verified a Wyoming `describe` exchange, and opened `micAsr` at 16 kHz mono PCM16. Gemini transcribed a spoken question from the Echo and generated a spoken reply. The user heard the reply before the first short trial ended.

The launcher restored PuffinApp and removed the daemon, temporary files, firewall rule, and USB forward after the trial. The initial daemon startup reported missing optional whisper and device-attestation resources and a LASP listening-mode IPC warning. Those messages did not prevent the tested audio exchange. No installer, firmware flashing, or persistent system changes were used.

A 60-second full-duplex trial returned several replies in one Gemini session. Gemini also transcribed part of its own speaker output and generated an unsolicited reply. The adapter now suppresses microphone uploads during playback and for 300 ms afterward by default.

The guarded hardware trial completed two contextual turns with no observed self-trigger. The Echo logged that physical mute stopped its Wyoming microphone stream. After unmuting, the next spoken follow-up reached Gemini. The user tried speaking over playback and confirmed that it did not interrupt, as expected with uploads paused during playback. Use `--duplex` only for explicit echo-cancellation and barge-in tests. Reliable spoken interruption remains open.

The Windows launcher in `scripts/start.ps1` now starts `scripts/echo-session.py` without a fixed conversation deadline. The Echo uses an eight-second heartbeat timeout to stop the daemon and restore Alexa. Both orderly shutdown and a simulated host stall with the ADB shell left open were verified on the Echo. A physical cable pull and a long conversation with this launcher remain untested. Boot-time replacement remains pending.
