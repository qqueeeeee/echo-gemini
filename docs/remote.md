# Remote host setup

The Echo initiates an outbound TLS connection to the Gemini host. The Echo verifies the host certificate's SHA-256 pin, and the host authenticates the Echo with a random token. Wyoming stays on-device behind a loopback-only firewall rule. The Gemini API key stays on the host.

## On the home PC or SSH server

Install `requirements.txt`, set `GEMINI_API_KEY` and a random 64-character hexadecimal `ECHO_REMOTE_TOKEN` in the local `.env`, and restrict access to that file. Generate the tunnel token with `python -c "import secrets; print(secrets.token_hex(32))"`. Generate and protect a TLS keypair, then run the remote host. For example, on a Linux host with OpenSSL:

```sh
umask 077
mkdir -p remote-secrets
openssl req -x509 -newkey rsa:3072 -sha256 -days 365 -nodes \
  -subj /CN=gemini-echo -keyout remote-secrets/host.key -out remote-secrets/host.crt
python remote_host.py --cert remote-secrets/host.crt --key remote-secrets/host.key \
  --bind 0.0.0.0 --port 8443
```

The launcher prints the certificate pin. The Echo must be able to reach the host's TCP endpoint from its Wi-Fi network. An SSH login alone does not make that endpoint reachable. A home host behind a router needs a private routed connection or a reachable TLS endpoint. A VPS can serve the TLS endpoint if its firewall and the office network allow it.

## Stage the Echo

On Windows, save a private `remote-secrets/tunnel.json` with the reachable host and port, certificate pin printed by the host, and the same tunnel token:

```json
{"Host":"your-host.example:8443","Pin":"YOUR_CERTIFICATE_SHA256","Token":"YOUR_REMOTE_TOKEN"}
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build-remote.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/stage-remote.ps1 -Serial YOUR_SERIAL -Config remote-secrets/tunnel.json
```

Then join the Echo to a known Wi-Fi network and verify reachability. For an initial supervised test, run `adb -s YOUR_SERIAL shell sh /data/local/tmp/gemini-echo-remote/remote-session.sh`. This temporarily pauses PuffinApp and restores it when stopped. The temporary supervisor is ready for a network test, and has no boot hook. Unplugging power ends it. Automatic start after a cold boot needs a separate, reversible deployment for the actual firmware.

## Verified and pending

- Verified that the ARMv7 tunnel runs on the Echo and relays test bytes in both directions over pinned TLS with token authentication. The test used ADB reverse to simulate a reachable network without using a real API key or microphone.
- Pending the actual office Wi-Fi, host endpoint, remote speech test, and reboot recovery. The temporary test files and forwards were removed.
- No system or boot partition was modified. The inspected upstream Biscuit automatic-start path uses a system init service and SELinux changes. This Echo has no verified user-space startup hook.
