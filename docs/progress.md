# Progress and firmware notes

- Implemented a Windows CLI, official SDK Live adapter, an Android bridge candidate, and independent playback and capture probes. Socket framing, backpressure via playback acknowledgment, and bounded capture queues are implemented.
- Windows verification passed for the signed APK build, Python dependency consistency, CLI startup, and two offline bridge tests covering bidirectional framing and malformed input.
- ADB verified the connected Echo as `biscuit_puffin`, ARMv7, FireOS build `NS65751`. ALSA playback and capture endpoints were present, and ADB could read the keypad privacy latch.
- The APK install failed because the Android package service is absent. The firmware also lacks `app_process` and `framework.jar`.
- The user heard the 440 Hz test tone through the Echo's built-in speaker using stock `tinyplay` on its default route. ADB did not return before the eight-second timeout. The temporary WAV was removed, and no playback process remained.
- Clean playback completion, continuous streaming, microphone privacy behavior during capture, cable reconnect, and end-to-end conversation remain unverified. The installed `libmixerAPI.so` is a candidate for the firmware-native bridge.

## Stock player tests on NS65751

- The audible test used `adb -s G090LF11738637JJ shell /system/bin/tinyplay /data/local/tmp/gemini-echo-0aee391bd311449dbfd5678914186772.wav`. The temporary WAV was signed 16-bit PCM, stereo, 48 kHz, with a half-second 440 Hz tone. The default interface is ALSA card 0, device 0, MediaTek MultiMedia1 playback (`/dev/snd/pcmC0D0p`). A later FIFO test matched the ALSA owner PID to `tinyplay`.
- Two repeat file plays both hit the three-second device-side timeout and were terminated with SIGTERM. After the tests the PCM endpoint reported `closed` and no `tinyplay` process remained. The original tone was audible, but the timed-out runs do not establish that all samples drained.
- The player took a WAV filename and exposed no raw PCM or stdin option. `tinyplay /proc/self/fd/0` could not open the ADB shell's socket-backed stdin.
- The player accepted a named pipe containing a WAV header and PCM samples. In a paced one-second silent WAV test the writer finished, but playback still required termination. The ALSA hardware pointer advanced from 64 to 5,104 frames over about 2.3 seconds, well below the 48 kHz source rate. That supports slow progress through the playback path, with no evidence of a process stuck only after a completed drain. Keep the stock player as the known audible diagnostic path. Hold off on using it for live replies.
- The device has a running Amazon mixer and its ARMv7 `libmixerAPI.so` exports `MixerOpenRec`, `MixerOpenRecCh`, `MixerGetBufSize`, `MixerGetRate`, `MixerGetNumCh`, `MixerGetSampleSizeBits`, `MixerOpenPlay`, and `MixerClose`. Echo Dot Assist uses `micAsr` for beamformed, echo-cancelled 16 kHz mono PCM16 capture and the TTS playback stream to keep the echo-cancellation reference. Its documentation also describes `micHfp` as a separate stream and reports one client per capture stream type. Test capture only after confirming privacy latch behavior and checking for a stock service using the stream. No capture channel was opened in this investigation.
- Live authentication and quota are pending a user-side key. No PC audio devices are used.
- Echo cancellation, barge-in, LEDs, buttons, tool calls, desktop controls, wake word, and Wi-Fi remain open.

## Source review

### Native microphone probe on NS65751

- Built `native/mic-probe.c` for ARMv7 and used only a temporary executable under `/data/local/tmp`. With the physical mute button enabled, the latch read `1` and the probe refused capture before loading the mixer library. After unmuting, the latch read `0`.
- The unmuted probe opened a client-side `micAsr` handle, but the mixer daemon logged that it could not open the new stream descriptor. Three reads timed out with status 110. Zero PCM bytes reached the PC, so no WAV was saved. The descriptor, shared-memory name, and temporary executable were gone after the test.
- The stock descriptors use group `aipc` (GID 2901) and mode `0660`. A descriptor-only probe reproduced the open failure with GID 0. With only the temporary process's primary group set to 2901, the mixer accepted the descriptor and logged `micAsr` at 16 kHz mono. The probe never read audio buffers.
- The successful registration briefly displaced PuffinApp's stock ASR stream. PuffinApp automatically reopened its stream, and the mixer then evicted the probe. On this build, `micAsr` and `micMultiChAsr` compete for the same ASR input. Avoid repeating `micAsr` while stock capture is running. Evaluate `micHfp` as a separate candidate, with the privacy latch enforced.
- The `micHfp` probe used GID 2901 and captured exactly 64,000 PCM bytes. Both stock mixer descriptors remained unchanged during the registration test and after capture. Temporary probe files and descriptors were removed. The sample contains nonzero audio, with peak 1,233 and RMS 28.6 on a signed 16-bit scale. Whether speech is intelligible needs listening confirmation.
- The probe uses hex framing for its bounded sample because the first two output formats returned more bytes than the PCM count. The host decodes the payload and validates the length before writing its 16 kHz mono WAV. Continuous production streaming still needs a binary transport test.

- [echo-dot-assist](https://github.com/Gamer92000/echo-dot-assist/blob/main/devices/biscuit/README.md) documents `biscuit`, Amazon mixer libraries, and the keypad privacy latch. Its mixer-based audio path is a follow-up if the Android API path is unavailable. Exact installed-build compatibility needs a device probe.
- [EchoMuse](https://github.com/wilbowes/EchoMuse/blob/main/docs/rooting.md) supports `biscuit` with its own Linux userspace. Its installation path is outside the stock FireOS prototype.
- [Overdub](https://github.com/bboe/overdub) targets rooted FireOS 5.5.5.4 with Magisk. Its audio approach is a reference, with no verified compatibility for this FireOS 6 build.
- [Amonet branch](https://github.com/R0rt1z2/amonet/tree/mt8163-biscuit) is the bootloader project from the brief. The linked branch could not be accessed during review.
- [TWRP device tree](https://github.com/R0rt1z2/twrp_device_amazon_biscuit) is for recovery on `biscuit`.
- [Echo Dot Modding](https://github.com/TheMysticle/Echo-Dot-Modding) provides a reference for ring control. Its Magisk scripts and Wi-Fi ADB setup are outside this prototype.

## Architecture

The removable Android package exposes a per-launch abstract socket. ADB forwards it to a local Windows TCP port. The bridge expects a one-byte mode, then big-endian frames with a one-byte type and four-byte payload length. PCM payloads are signed 16-bit little-endian mono. Microphone frames are 20 ms at 16 kHz and output packets are up to 20 ms at 24 kHz. The separate Live adapter consumes and produces those streams. The Android service opens audio after a socket client supplies a mode and closes it on disconnect. Microphone capture checks the privacy latch before opening the recorder and after each read. The host suppresses microphone uploads while output is playing.
