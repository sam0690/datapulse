import asyncio
import re
from datetime import datetime
from functools import lru_cache
from typing import Any

import boto3
import structlog
from botocore.client import Config
from botocore.exceptions import ClientError

from app.core.config import get_settings

log = structlog.get_logger()


def region_of(endpoint: str) -> str:
    """B2 signs requests for the region named in its endpoint (s3.<region>.backblazeb2.com); others accept any."""
    m = re.search(r"s3\.([a-z0-9-]+)\.backblazeb2\.com", endpoint)
    return m.group(1) if m else "us-east-1"


class StorageService:
    """S3 API over Backblaze B2 (prod) or RustFS (dev). Switching provider = config only (§13.9)."""

    def __init__(self) -> None:
        s = get_settings()
        self.region = s.storage_region or region_of(s.storage_endpoint_url)
        self._client: Any = boto3.client(
            "s3",
            endpoint_url=s.storage_endpoint_url,
            aws_access_key_id=s.storage_access_key_id,
            aws_secret_access_key=s.storage_secret_access_key,
            region_name=self.region,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                # boto3 >= 1.36 adds checksum headers to uploads by default. B2 and other S3 clones reject or
                # mishandle them, and a browser PUT to a presigned URL would not send them anyway.
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        )
        self.attachments_bucket = s.storage_bucket_attachments
        self.exports_bucket = s.storage_bucket_exports
        # Applied here only, so keys in the database stay unprefixed. Listing is confined to it too,
        # which keeps the nightly orphan cleanup away from anything else in a shared bucket.
        folder = s.storage_key_prefix.strip("/")
        self.prefix = f"{folder}/" if folder else ""

    # presigning is local crypto, no network
    def presign_put(self, bucket: str, key: str, content_type: str, expires: int = 300) -> str:
        return str(
            self._client.generate_presigned_url(
                "put_object",
                Params={"Bucket": bucket, "Key": self.prefix + key, "ContentType": content_type},
                ExpiresIn=expires,
            )
        )

    def presign_get(
        self, bucket: str, key: str, filename: str | None = None, expires: int = 300
    ) -> str:
        params: dict[str, str] = {"Bucket": bucket, "Key": self.prefix + key}
        if filename:
            params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
        return str(
            self._client.generate_presigned_url("get_object", Params=params, ExpiresIn=expires)
        )

    async def head(self, bucket: str, key: str) -> dict[str, Any] | None:
        try:
            r = await asyncio.to_thread(
                self._client.head_object, Bucket=bucket, Key=self.prefix + key
            )
        except ClientError as e:
            if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                return None
            raise
        return {"size": r["ContentLength"], "content_type": r.get("ContentType")}

    async def get_bytes(
        self, bucket: str, key: str, first: int | None = None, last: int | None = None
    ) -> bytes:
        kw: dict[str, Any] = {"Bucket": bucket, "Key": self.prefix + key}
        if first is not None:
            kw["Range"] = f"bytes={first}-{last if last is not None else ''}"

        def _get() -> bytes:
            return bytes(self._client.get_object(**kw)["Body"].read())

        return await asyncio.to_thread(_get)

    async def put_bytes(self, bucket: str, key: str, data: bytes, content_type: str) -> None:
        await asyncio.to_thread(
            self._client.put_object,
            Bucket=bucket,
            Key=self.prefix + key,
            Body=data,
            ContentType=content_type,
        )

    async def list_objects(self, bucket: str, prefix: str = "") -> list[tuple[str, datetime]]:
        """(key, last modified) for everything under prefix. ponytail: fine for nightly housekeeping, not for requests."""

        def _list() -> list[tuple[str, datetime]]:
            out: list[tuple[str, datetime]] = []
            for page in self._client.get_paginator("list_objects_v2").paginate(
                Bucket=bucket, Prefix=self.prefix + prefix
            ):
                out += [
                    (o["Key"].removeprefix(self.prefix), o["LastModified"])
                    for o in page.get("Contents", [])
                ]
            return out

        return await asyncio.to_thread(_list)

    async def delete(self, bucket: str, key: str) -> None:
        await asyncio.to_thread(self._client.delete_object, Bucket=bucket, Key=self.prefix + key)

    async def set_cors(self, bucket: str, origins: list[str]) -> None:
        """Let browsers PUT and GET presigned URLs from these origins (uploads go straight from the page)."""
        rules = {
            "CORSRules": [
                {
                    "AllowedOrigins": origins,
                    "AllowedMethods": ["GET", "PUT", "HEAD"],
                    "AllowedHeaders": ["*"],
                    "ExposeHeaders": ["ETag"],
                    "MaxAgeSeconds": 3600,
                }
            ]
        }
        await asyncio.to_thread(
            self._client.put_bucket_cors, Bucket=bucket, CORSConfiguration=rules
        )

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
