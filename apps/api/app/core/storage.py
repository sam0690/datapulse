import asyncio
from functools import lru_cache
from typing import Any

import boto3
import structlog
from botocore.client import Config
from botocore.exceptions import ClientError

from app.core.config import get_settings

log = structlog.get_logger()


class StorageService:
    """S3 API over Backblaze B2 (prod) or RustFS (dev). Switching provider = config only (§13.9)."""

    def __init__(self) -> None:
        s = get_settings()
        self._client: Any = boto3.client(
            "s3",
            endpoint_url=s.storage_endpoint_url,
            aws_access_key_id=s.storage_access_key_id,
            aws_secret_access_key=s.storage_secret_access_key,
            region_name="us-east-1",
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )
        self.attachments_bucket = s.storage_bucket_attachments
        self.exports_bucket = s.storage_bucket_exports

    # presigning is local crypto, no network
    def presign_put(self, bucket: str, key: str, content_type: str, expires: int = 300) -> str:
        return str(
            self._client.generate_presigned_url(
                "put_object",
                Params={"Bucket": bucket, "Key": key, "ContentType": content_type},
                ExpiresIn=expires,
            )
        )

    def presign_get(
        self, bucket: str, key: str, filename: str | None = None, expires: int = 300
    ) -> str:
        params: dict[str, str] = {"Bucket": bucket, "Key": key}
        if filename:
            params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
        return str(
            self._client.generate_presigned_url("get_object", Params=params, ExpiresIn=expires)
        )

    async def head(self, bucket: str, key: str) -> dict[str, Any] | None:
        try:
            r = await asyncio.to_thread(self._client.head_object, Bucket=bucket, Key=key)
        except ClientError as e:
            if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                return None
            raise
        return {"size": r["ContentLength"], "content_type": r.get("ContentType")}

    async def delete(self, bucket: str, key: str) -> None:
        await asyncio.to_thread(self._client.delete_object, Bucket=bucket, Key=key)

    async def ensure_buckets(self) -> None:
        for b in (self.attachments_bucket, self.exports_bucket):
            try:
                await asyncio.to_thread(self._client.head_bucket, Bucket=b)
            except ClientError:
                await asyncio.to_thread(self._client.create_bucket, Bucket=b)
                log.info("bucket_created", bucket=b)


@lru_cache
def get_storage() -> StorageService:
    return StorageService()
