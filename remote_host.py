"""Host for an Echo's outbound TLS tunnel. Run on the PC or SSH server."""

import argparse
import asyncio
import hashlib
import hmac
import os
from pathlib import Path
import ssl

from dotenv import load_dotenv

from gemini_live import GeminiLive
from wyoming_bridge import run_wyoming_session


async def serve(args, token):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(args.cert, args.key)
    active = False

    async def echo(reader, writer):
        nonlocal active
        authenticated = False
        try:
            hello = await asyncio.wait_for(reader.readuntil(b"\n"), 5)
            if active or not hmac.compare_digest(hello, token + b"\n"):
                return
            active = authenticated = True
            writer.write(b"OK\n")
            await writer.drain()
            provider = GeminiLive.from_environment()
            async with provider.client.aio:
                while not reader.at_eof():
                    async with provider.connect() as live:
                        await run_wyoming_session(provider, live, reader, writer, duplex=False)
        except (OSError, EOFError, TimeoutError, asyncio.LimitOverrunError):
            pass
        except Exception as error:
            print(f"Echo session ended ({type(error).__name__}).", flush=True)
        finally:
            if authenticated:
                active = False
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 2)
            except (OSError, TimeoutError):
                pass

    server = await asyncio.start_server(
        echo, args.bind, args.port, ssl=context, ssl_handshake_timeout=8, limit=8192,
    )
    print(f"Listening for an authenticated Echo on port {args.port}.", flush=True)
    async with server:
        await server.serve_forever()


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cert", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8443)
    args = parser.parse_args()
    token = os.getenv("ECHO_REMOTE_TOKEN", "")
    try:
        if len(token) != 64 or len(bytes.fromhex(token)) != 32:
            raise ValueError
    except ValueError:
        parser.error("ECHO_REMOTE_TOKEN must be 32 random bytes encoded as 64 hex digits")
    pem = args.cert.read_text().split("-----END CERTIFICATE-----", 1)[0]
    cert = ssl.PEM_cert_to_DER_cert(pem + "-----END CERTIFICATE-----\n")
    print(f"Echo certificate pin: {hashlib.sha256(cert).hexdigest()}")
    try:
        asyncio.run(serve(args, token.encode("ascii")))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
