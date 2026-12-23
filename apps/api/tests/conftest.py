"""Test DB bootstrap. Runs before `app` is imported so the engine points at the test DB."""

import asyncio
import os
import subprocess
import uuid
from collections.abc import AsyncIterator

import asyncpg
import pytest
from httpx import ASGITransport, AsyncClient

TEST_DB = "datapulse_test"
PG_PORT = os.environ.get("TEST_PG_PORT", "5433")
os.environ["DATABASE_URL"] = (
    f"postgresql+asyncpg://datapulse:datapulse@localhost:{PG_PORT}/{TEST_DB}"
)
os.environ["REDIS_URL"] = "redis://localhost:6379/15"
# Always the local store: .env may point at a real bucket.
os.environ.update(
    STORAGE_ENDPOINT_URL="http://localhost:9000",
    STORAGE_REGION="us-east-1",
    STORAGE_KEY_PREFIX="",
    STORAGE_ACCESS_KEY_ID="minioadmin",
    STORAGE_SECRET_ACCESS_KEY="minioadmin",
    STORAGE_BUCKET_ATTACHMENTS="datapulse-attachments-dev",
    STORAGE_BUCKET_EXPORTS="datapulse-exports-dev",
)


async def _ensure_db() -> None:
    conn = await asyncpg.connect(f"postgresql://datapulse:datapulse@localhost:{PG_PORT}/postgres")
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname=$1", TEST_DB):
            await conn.execute(f"CREATE DATABASE {TEST_DB}")
    finally:
        await conn.close()


asyncio.run(_ensure_db())
for step in (["downgrade", "base"], ["upgrade", "head"]):
    subprocess.run(["alembic", *step], check=True, capture_output=True)

from app.core.db import SessionLocal  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.users.models import Role, User, UserRole  # noqa: E402


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


class UserFactory:
    password = "correct horse battery"
    _hash = hash_password(password)  # hash once; argon2 is deliberately slow

    async def __call__(self, *roles: str, active: bool = True) -> User:
        async with SessionLocal() as s, s.begin():
            u = User(
                id=uuid.uuid4(),
                email=f"{uuid.uuid4().hex[:8]}@example.com",
                full_name="Test User",
                password_hash=self._hash,
                is_active=active,
            )
            s.add(u)
            await s.flush()
            for name in roles:
                rid = await s.scalar(
                    Role.__table__.select().with_only_columns(Role.id).where(Role.name == name)
                )
                s.add(UserRole(user_id=u.id, role_id=rid))
            return u


@pytest.fixture
def make_user() -> UserFactory:
    return UserFactory()
