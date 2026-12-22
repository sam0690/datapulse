import hashlib
import json
import uuid

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.core.redis import redis_client

IDEM_TTL = 3600
# Responses holding one-time secrets must never be cached.
IDEM_SKIP = ("/api/v1/auth/", "/api/v1/users/invite")


def install_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_id(request: Request, call_next):  # type: ignore[no-untyped-def]
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=rid)
        response: Response = await call_next(request)
        response.headers["x-request-id"] = rid
        return response

    @app.middleware("http")
    async def idempotency(request: Request, call_next):  # type: ignore[no-untyped-def]
        key = request.headers.get("idempotency-key")
        if request.method != "POST" or not key or request.url.path.startswith(IDEM_SKIP):
            return await call_next(request)
        who = hashlib.sha256((request.cookies.get("dp_access") or "").encode()).hexdigest()[:16]
        rkey = f"idem:{who}:{request.url.path}:{key}"
        cached = await redis_client.get(rkey)
        if cached == "pending":
            return JSONResponse({"title": "Conflict", "status": 409, "detail": "Request in flight"}, 409,
                                media_type="application/problem+json")  # fmt: skip
        if cached:
            c = json.loads(cached)
            return Response(c["body"], c["status"], media_type=c["media_type"])
        if not await redis_client.set(rkey, "pending", nx=True, ex=60):
            return JSONResponse({"title": "Conflict", "status": 409, "detail": "Request in flight"}, 409,
                                media_type="application/problem+json")  # fmt: skip
        response: Response = await call_next(request)
        body = b"".join([chunk async for chunk in response.body_iterator])  # type: ignore[attr-defined]
        if response.status_code < 500:
            await redis_client.set(
                rkey,
                json.dumps({"status": response.status_code, "body": body.decode(),
                            "media_type": response.media_type or "application/json"}),
                ex=IDEM_TTL,
            )  # fmt: skip
        else:
            await redis_client.delete(rkey)
        return Response(body, response.status_code, dict(response.headers), response.media_type)
