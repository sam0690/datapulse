import asyncio
import struct
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from app.core import clamav
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.storage import get_storage
from app.modules.attachments.cleanup import delete_orphan_uploads
from tests.conftest import UserFactory
from tests.test_attachments import A, incident, login, png, process, upload


@pytest.fixture
async def fake_clamd() -> AsyncIterator[int]:
    """Speaks just enough of the clamd INSTREAM protocol. Anything containing EICAR is a virus."""

    async def handle(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        assert await r.readuntil(b"\0") == b"zINSTREAM\0"
        body = b""
        while (n := struct.unpack("!I", await r.readexactly(4))[0]) > 0:
            body += await r.readexactly(n)
        w.write(b"stream: Eicar-Test-Signature FOUND\0" if b"EICAR" in body else b"stream: OK\0")
        await w.drain()
        w.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    yield server.sockets[0].getsockname()[1]
    server.close()
    await server.wait_closed()


async def test_scan_clean_infected_and_unreachable(fake_clamd: int) -> None:
    assert await clamav.scan(b"hello" * 100_000, "127.0.0.1", fake_clamd) is None  # several chunks
    assert (
        await clamav.scan(b"x" * 70_000 + b"EICAR" + b"y" * 10, "127.0.0.1", fake_clamd)
        == "Eicar-Test-Signature"
    )
    with pytest.raises(clamav.ScanUnavailable):
        await clamav.scan(b"x", "127.0.0.1", 1)  # nothing listens there
    with pytest.raises(clamav.ScanUnavailable):
        await clamav.scan(b"x", None, None)  # not configured


async def test_infected_upload_is_removed_and_a_down_scanner_leaves_it_pending(
    client: AsyncClient, make_user: UserFactory, fake_clamd: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = get_settings()
    monkeypatch.setattr(cfg, "clamd_host", "127.0.0.1")
    monkeypatch.setattr(cfg, "clamd_port", fake_clamd)
    await login(client, make_user, "monitor")
    inc = await incident(client)

    ok = await upload(client, inc, png())
    done = (await client.post(f"{A}/complete", json={"attachment_id": ok["attachment_id"]})).json()
    assert await process(done["id"]) == "clean"

    bad = await upload(
        client, inc, png() + b"EICAR"
    )  # still a valid PNG header, scanner flags the tail
    done = (await client.post(f"{A}/complete", json={"attachment_id": bad["attachment_id"]})).json()
    assert await process(done["id"]) == "infected"
    assert (await client.get(f"{A}/{done['id']}/download")).status_code in (
        404,
        409,
        410,
    )  # never served
    assert await keys_of(bad["attachment_id"]) == []  # object deleted

    monkeypatch.setattr(cfg, "clamd_port", 1)  # scanner down: retried later, stays pending
    third = await upload(client, inc, png((20, 20)))
    done = (
        await client.post(f"{A}/complete", json={"attachment_id": third["attachment_id"]})
    ).json()
    with pytest.raises(clamav.ScanUnavailable):
        await process(done["id"])


async def keys_of(attachment_id: str) -> list[str]:
    st = get_storage()
    return [k for k, _ in await st.list_objects(st.attachments_bucket) if attachment_id in k]


async def test_orphan_uploads_are_deleted_after_a_day(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    inc = await incident(client)
    kept = await upload(client, inc, png())
    await client.post(f"{A}/complete", json={"attachment_id": kept["attachment_id"]})  # has a row
    orphan = await upload(client, inc, png((30, 30)))  # PUT, never completed
    assert await keys_of(orphan["attachment_id"])

    async with SessionLocal() as s:
        await delete_orphan_uploads(s, datetime.now(UTC))  # too fresh to judge
    assert await keys_of(orphan["attachment_id"])
    async with SessionLocal() as s:
        assert await delete_orphan_uploads(s, datetime.now(UTC) + timedelta(hours=25)) >= 1
    assert await keys_of(orphan["attachment_id"]) == []
    assert await keys_of(kept["attachment_id"])  # the completed upload stays


async def test_cleanup_keeps_exported_pdfs_in_a_shared_bucket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deleted: list[str] = []
    old = datetime.now(UTC) - timedelta(days=2)

    class Store:
        attachments_bucket = "one-bucket"

        async def list_objects(self, _: str) -> list[tuple[str, datetime]]:
            return [("pipeline-docs/d/v1.pdf", old), ("incident/i/orphan.png", old)]

        async def delete(self, _: str, key: str) -> None:
            deleted.append(key)

    class Result:
        def all(self) -> list[tuple[str, None]]:
            return []

    class Db:
        async def execute(self, _: object) -> Result:
            return Result()

        async def scalars(self, _: object) -> list[str]:
            return ["pipeline-docs/d/v1.pdf"]

    monkeypatch.setattr("app.modules.attachments.cleanup.get_storage", Store)
    assert await delete_orphan_uploads(Db(), datetime.now(UTC)) == 1  # type: ignore[arg-type]
    assert deleted == ["incident/i/orphan.png"]
