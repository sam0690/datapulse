import pytest

from app.core.config import get_settings
from app.core.storage import StorageService, region_of


@pytest.mark.parametrize(
    ("endpoint", "region"),
    [
        ("https://s3.eu-central-003.backblazeb2.com", "eu-central-003"),
        ("https://s3.us-west-004.backblazeb2.com/", "us-west-004"),
        ("http://localhost:9000", "us-east-1"),
        ("https://abc.r2.cloudflarestorage.com", "us-east-1"),
    ],
)
def test_region_comes_from_the_b2_endpoint(endpoint: str, region: str) -> None:
    assert region_of(endpoint) == region


def test_presigned_put_has_no_checksum_parameters() -> None:
    """B2 rejects boto3's default CRC32 additions, and a browser PUT would not send them."""
    url = StorageService().presign_put("b", "k", "image/png")
    assert "checksum" not in url.lower() and "X-Amz-Signature" in url


async def test_key_prefix_confines_every_operation(monkeypatch: pytest.MonkeyPatch) -> None:
    """A shared bucket: nothing outside the folder may be listed (and so cleaned up) or touched."""
    monkeypatch.setattr(get_settings(), "storage_key_prefix", "datapulse")
    st = StorageService()
    calls: list[str] = []

    class Fake:
        def get_paginator(self, _: str) -> "Fake":
            return self

        def paginate(self, Bucket: str, Prefix: str) -> list[dict[str, object]]:
            calls.append(Prefix)
            return [{"Contents": [{"Key": "datapulse/a.png", "LastModified": None}]}]

        def delete_object(self, Bucket: str, Key: str) -> None:
            calls.append(Key)

    assert "/b/datapulse/k?" in st.presign_put("b", "k", "image/png")
    assert "/b/datapulse/k?" in st.presign_get("b", "k")
    st._client = Fake()
    assert [k for k, _ in await st.list_objects("b")] == ["a.png"]
    await st.delete("b", "a.png")
    assert calls == ["datapulse/", "datapulse/a.png"]
