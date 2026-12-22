import pytest

from app.modules.attachments import files

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 20
JPG = b"\xff\xd8\xff\xe0" + b"\0" * 20
WEBP = b"RIFF\x10\0\0\0WEBPVP8 "
PDF = b"%PDF-1.7\n"
HEIC = b"\0\0\0\x18ftypheic\0\0\0\0"


@pytest.mark.parametrize(
    "ct,head",
    [
        ("image/png", PNG),
        ("image/jpeg", JPG),
        ("image/webp", WEBP),
        ("application/pdf", PDF),
        ("image/heic", HEIC),
    ],
)
def test_good_magic(ct: str, head: bytes) -> None:
    assert files.matches_magic(ct, head)


@pytest.mark.parametrize(
    "ct,head",
    [
        ("image/png", JPG),
        ("application/pdf", PNG),
        ("image/jpeg", b""),
        ("text/html", b"<html>"),
        ("image/heic", PDF),
    ],
)
def test_bad_magic(ct: str, head: bytes) -> None:
    assert not files.matches_magic(ct, head)


def test_safe_filename() -> None:
    assert files.safe_filename("../../etc/passwd") == "passwd"
    assert files.safe_filename('a"b\x00c.png') == "abc.png"
    assert files.safe_filename("C:\\x\\shot.png") == "shot.png"
    assert files.safe_filename("   ") == "file"
