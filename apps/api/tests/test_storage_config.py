import pytest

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
