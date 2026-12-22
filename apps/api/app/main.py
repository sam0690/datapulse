from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import APIRouter, FastAPI, Response
from sqlalchemy import text

from app.core.config import check_production, get_settings
from app.core.db import engine
from app.core.errors import install_error_handlers
from app.core.logging import setup_logging
from app.core.middleware import install_middleware
from app.core.redis import redis_client
from app.core.storage import get_storage
from app.core.ws import router as ws_router
from app.modules.admin.router import router as admin_router
from app.modules.attachments.router import router as attachments_router
from app.modules.auth.router import router as auth_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.docs.router import router as docs_router
from app.modules.handovers.router import router as handovers_router
from app.modules.incidents.router import router as incidents_router
from app.modules.notifications.router import router as notifications_router
from app.modules.pipelines.router import router as pipelines_router
from app.modules.search.router import router as search_router
from app.modules.shifts.router import router as shifts_router
from app.modules.tasks.router import router as tasks_router
from app.modules.teams.router import router as teams_router
from app.modules.users.router import router as users_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    check_production(get_settings())
    setup_logging(get_settings().log_level)
    try:  # dev convenience; prod buckets are provisioned by hand (§13.9)
        await get_storage().ensure_buckets()
    except Exception as e:  # noqa: BLE001
        structlog.get_logger().warning("storage_unavailable", error=str(e))
    yield
    await engine.dispose()
    await redis_client.aclose()


app = FastAPI(title="DataPulse API", version="0.1.0", lifespan=lifespan)
install_error_handlers(app)
install_middleware(app)

api = APIRouter(prefix="/api/v1")


api.include_router(auth_router)
api.include_router(users_router)
api.include_router(teams_router)
api.include_router(pipelines_router)
api.include_router(incidents_router)
api.include_router(attachments_router)
api.include_router(tasks_router)
api.include_router(search_router)
api.include_router(shifts_router)
api.include_router(handovers_router)
api.include_router(docs_router)
api.include_router(notifications_router)
api.include_router(dashboard_router)
api.include_router(admin_router)


app.include_router(api)
app.include_router(ws_router)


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
