"""Allowed upload types and magic-byte checks (INC-8, §13.9). Pure functions."""

import re
from collections.abc import Callable

MAX_BYTES = 25 * 1024 * 1024
HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}


def _png(h: bytes) -> bool:
    return h.startswith(b"\x89PNG\r\n\x1a\n")


def _jpeg(h: bytes) -> bool:
    return h.startswith(b"\xff\xd8\xff")


def _webp(h: bytes) -> bool:
    return h[:4] == b"RIFF" and h[8:12] == b"WEBP"


def _pdf(h: bytes) -> bool:
    return h.startswith(b"%PDF-")


def _heic(h: bytes) -> bool:
    return h[4:8] == b"ftyp" and h[8:12] in HEIC_BRANDS


# content type -> (extension, magic check, can make a thumbnail)
ALLOWED: dict[str, tuple[str, Callable[[bytes], bool], bool]] = {
    "image/png": ("png", _png, True),
    "image/jpeg": ("jpg", _jpeg, True),
    "image/webp": ("webp", _webp, True),
    "image/heic": (
        "heic",
        _heic,
        False,
    ),  # ponytail: no HEIC thumbnails (needs pillow-heif); download only
    "application/pdf": ("pdf", _pdf, False),
}


def matches_magic(content_type: str, head: bytes) -> bool:
    spec = ALLOWED.get(content_type)
    return bool(spec and spec[1](head))


def safe_filename(name: str) -> str:
    """Keep the user's name for display, minus path parts and control characters."""
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r"[\x00-\x1f\x7f\"]", "", name).strip()
    return (name or "file")[:200]
