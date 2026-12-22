"""Recreate the e2e database from scratch: migrate, then seed one admin.

Usage (cwd apps/api): E2E_DB=datapulse_e2e uv run python scripts/e2e_db.py
Env: PGHOST/PGPORT/PGUSER/PGPASSWORD (defaults match infra/compose).
"""

import asyncio
import os
import subprocess

import asyncpg

HOST = os.environ.get("PGHOST", "localhost")
PORT = os.environ.get("PGPORT", "5433")
USER = os.environ.get("PGUSER", "datapulse")
PASSWORD = os.environ.get("PGPASSWORD", "datapulse")
DB = os.environ.get("E2E_DB", "datapulse_e2e")
ADMIN = ("admin@example.com", "E2E Admin", "e2e-password-1")


async def recreate() -> None:
    conn = await asyncpg.connect(f"postgresql://{USER}:{PASSWORD}@{HOST}:{PORT}/postgres")
    try:
        await conn.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
        await conn.execute(f"CREATE DATABASE {DB}")
    finally:
        await conn.close()


asyncio.run(recreate())
env = {**os.environ, "DATABASE_URL": f"postgresql+asyncpg://{USER}:{PASSWORD}@{HOST}:{PORT}/{DB}"}
subprocess.run(["alembic", "upgrade", "head"], check=True, env=env)
subprocess.run(["python", "-m", "app.cli", "create-admin", *ADMIN], check=True, env=env)
