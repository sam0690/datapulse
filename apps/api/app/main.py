from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Response
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import engine
from app.core.errors import install_error_handlers
from app.core.logging import setup_logging
from app.core.redis import redis_client


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    setup_logging(get_settings().log_level)
    yield
    await engine.dispose()
    await redis_client.aclose()


app = FastAPI(title="DataPulse API", version="0.1.0", lifespan=lifespan)
install_error_handlers(app)

api = APIRouter(prefix="/api/v1")


@api.get("/_echo", include_in_schema=False)
async def echo(n: int) -> dict[str, int]:
    # ponytail: throwaway route so the 422 handler has a test target; remove with T0.5.
    return {"n": n}


app.include_router(api)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
async def readyz(response: Response) -> dict[str, str]:
    result = {"status": "ready", "db": "ok", "redis": "ok"}
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:
        result["db"] = "down"
    try:
        await redis_client.ping()
    except Exception:
        result["redis"] = "down"
    if "down" in result.values():
        result["status"] = "not_ready"
        response.status_code = 503
    return result
