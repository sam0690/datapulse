"""Minimal clamd client (INSTREAM over TCP). Enabled when CLAMD_HOST is set; dev runs without it."""

import asyncio
import struct

from app.core.config import get_settings

CHUNK = 64 * 1024


class ScanUnavailable(Exception):
    """clamd could not be reached or gave an answer we do not understand. Callers retry later."""


async def scan(data: bytes, host: str | None = None, port: int | None = None) -> str | None:
    """None when clean, else the signature name."""
    cfg = get_settings()
    host, port = host or cfg.clamd_host, port or cfg.clamd_port
    if not host:
        raise ScanUnavailable("CLAMD_HOST is not set")
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), 10)
        try:
            writer.write(b"zINSTREAM\0")
            for i in range(0, len(data), CHUNK):
                chunk = data[i : i + CHUNK]
                writer.write(struct.pack("!I", len(chunk)) + chunk)
            writer.write(struct.pack("!I", 0))
            await writer.drain()
            reply = (
                (await asyncio.wait_for(reader.readuntil(b"\0"), 120))
                .rstrip(b"\0")
                .decode(errors="replace")
            )
        finally:
            writer.close()
    except (TimeoutError, OSError, asyncio.IncompleteReadError) as e:
        raise ScanUnavailable(str(e)) from e
    # "stream: OK" | "stream: Eicar-Test-Signature FOUND" | "... ERROR"
    body = reply.split(":", 1)[-1].strip()
    if body == "OK":
        return None
    if body.endswith("FOUND"):
        return body.removesuffix("FOUND").strip() or "unknown"
    raise ScanUnavailable(reply)
