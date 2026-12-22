"""Usage:
uv run python -m app.cli create-admin EMAIL "Full Name" PASSWORD
uv run python -m app.cli storage-check [ORIGIN]       try the configured S3/B2 storage the way the app uses it
uv run python -m app.cli storage-cors ORIGIN [...]    allow browser uploads and downloads from these origins
"""

import asyncio
import sys
import uuid
from collections.abc import Awaitable
from typing import Any

from sqlalchemy import select

from app.core.db import SessionLocal, engine
from app.core.security import hash_password
from app.modules.users.models import Role, User, UserRole


async def create_admin(email: str, name: str, password: str) -> None:
    async with SessionLocal() as s, s.begin():
        if await s.scalar(select(User).where(User.email == email)):
            print(f"exists: {email}")
            return
        user = User(
            id=uuid.uuid4(), email=email, full_name=name, password_hash=hash_password(password)
        )
        role_id = await s.scalar(select(Role.id).where(Role.name == "admin"))
        s.add(user)
        await s.flush()
        s.add(UserRole(user_id=user.id, role_id=role_id))
        print(f"created admin: {email}")
    await engine.dispose()


async def storage_check(origin: str | None) -> int:
    """Each step prints PASS or FAIL with the likely cause. Exit code 1 if any step fails."""
    import httpx

    from app.core.config import get_settings
    from app.core.storage import StorageService

    cfg = get_settings()
    st = StorageService()
    print(
        f"endpoint {cfg.storage_endpoint_url}  region {st.region}  buckets {st.attachments_bucket}, {st.exports_bucket}"
    )
    failed = 0

    async def step(name: str, hint: str, coro: Awaitable[Any]) -> Any:
        nonlocal failed
        try:
            out = await coro
            print(f"PASS  {name}")
            return out
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL  {name}: {str(e)[:160]}\n      -> {hint}")
            return None

    key = f"healthcheck/{uuid.uuid4().hex}.txt"
    for bucket in (st.attachments_bucket, st.exports_bucket):
        await step(
            f"{bucket}: server-side write, read, delete",
            "check keys, bucket names, endpoint region",
            _roundtrip(st, bucket, key),
        )
    url_put = st.presign_put(st.attachments_bucket, key, "text/plain")
    async with httpx.AsyncClient(timeout=20) as h:

        async def browser_put() -> None:
            r = await h.put(url_put, content=b"hello", headers={"Content-Type": "text/plain"})
            r.raise_for_status()

        async def browser_get() -> None:
            r = await h.get(st.presign_get(st.attachments_bucket, key))
            r.raise_for_status()
            assert r.content == b"hello"

        await step(
            "presigned PUT (what the browser does)",
            "the key needs write access; region must match the endpoint",
            browser_put(),
        )
        await step("presigned GET", "the key needs read access", browser_get())
        if origin:

            async def cors() -> None:
                r = await h.options(
                    url_put,
                    headers={
                        "Origin": origin,
                        "Access-Control-Request-Method": "PUT",
                        "Access-Control-Request-Headers": "content-type",
                    },
                )
                allowed = r.headers.get("access-control-allow-origin")
                if allowed not in (origin, "*"):
                    raise RuntimeError(
                        f"no CORS for {origin} (answered {r.status_code}); run: storage-cors {origin}"
                    )

            await step(
                f"CORS preflight from {origin}",
                f"run: uv run python -m app.cli storage-cors {origin}",
                cors(),
            )
    await step(
        "cleanup", "the key may not be allowed to delete", st.delete(st.attachments_bucket, key)
    )
    print("storage OK" if not failed else f"{failed} step(s) failed")
    return 1 if failed else 0


async def _roundtrip(st: object, bucket: str, key: str) -> None:
    from app.core.storage import StorageService

    assert isinstance(st, StorageService)
    await st.put_bytes(bucket, key, b"hello", "text/plain")
    assert await st.head(bucket, key) is not None
    assert await st.get_bytes(bucket, key) == b"hello"
    await st.delete(bucket, key)


async def storage_cors(origins: list[str]) -> int:
    from app.core.storage import StorageService

    st = StorageService()
    for bucket in (st.attachments_bucket, st.exports_bucket):
        await st.set_cors(bucket, origins)
        print(f"CORS set on {bucket}: {', '.join(origins)}")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "create-admin" and len(sys.argv) == 5:
        asyncio.run(create_admin(*sys.argv[2:]))
    elif cmd == "storage-check" and len(sys.argv) <= 3:
        sys.exit(asyncio.run(storage_check(sys.argv[2] if len(sys.argv) == 3 else None)))
    elif cmd == "storage-cors" and len(sys.argv) >= 3:
        sys.exit(asyncio.run(storage_cors(sys.argv[2:])))
    else:
        sys.exit(__doc__)
