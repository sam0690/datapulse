from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response

from app.core.audit import audit
from app.core.config import get_settings
from app.core.roster import RosterUnavailable
from app.core.security import hash_password, verify_password
from app.modules.auth import service
from app.modules.auth.deps import CurrentUser, Session
from app.modules.auth.schemas import LoginIn, MeOut, PasswordIn

router = APIRouter(prefix="/auth", tags=["auth"])
REFRESH_PATH = "/api/v1/auth"


def _set_cookies(resp: Response, t: service.Tokens) -> None:
    s = get_settings()
    common = {"httponly": True, "secure": s.cookie_secure, "samesite": "lax"}
    resp.set_cookie("dp_access", t.access, max_age=s.access_ttl_minutes * 60, path="/", **common)  # type: ignore[arg-type]
    resp.set_cookie(
        "dp_refresh",
        t.refresh,
        max_age=s.refresh_ttl_days * 86400,
        path=REFRESH_PATH,
        **common,  # type: ignore[arg-type]
    )


def _clear(resp: Response) -> None:
    resp.delete_cookie("dp_access", path="/")
    resp.delete_cookie("dp_refresh", path=REFRESH_PATH)


def _client(req: Request) -> tuple[str | None, str | None]:
    return req.headers.get("user-agent"), req.client.host if req.client else None


@router.post("/login")
async def login(body: LoginIn, req: Request, resp: Response, s: Session) -> dict[str, str]:
    try:
        user = await service.authenticate(s, body.email, body.password)
    except service.AuthError:
        raise HTTPException(401, "Invalid username or password") from None
    except service.TooManyAttempts:
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes.") from None
    except RosterUnavailable:
        raise HTTPException(503, "The roster app is not answering") from None
    _set_cookies(resp, await service.issue(s, user, *_client(req)))
    await s.commit()
    return {"status": "ok"}


@router.post("/refresh")
async def refresh(
    req: Request, resp: Response, s: Session, dp_refresh: Annotated[str | None, Cookie()] = None
) -> dict[str, str]:
    if not dp_refresh:
        raise HTTPException(401, "No refresh token")
    try:
        tokens = await service.rotate(s, dp_refresh, *_client(req))
    except service.AuthError:
        _clear(resp)
        raise HTTPException(401, "Invalid refresh token") from None
    _set_cookies(resp, tokens)
    await s.commit()
    return {"status": "ok"}


@router.post("/logout", status_code=204)
async def logout(
    resp: Response, s: Session, dp_refresh: Annotated[str | None, Cookie()] = None
) -> None:
    if dp_refresh:
        await service.revoke(s, dp_refresh)
        await s.commit()
    _clear(resp)


@router.post("/password", status_code=204)
async def change_password(
    body: PasswordIn, req: Request, resp: Response, s: Session, user: CurrentUser
) -> None:
    # 422, not 401: the web client answers a 401 by refreshing the session and retrying
    if not (user.password_hash and verify_password(body.current_password, user.password_hash)):
        raise HTTPException(422, "Current password is wrong")
    if body.new_password == body.current_password:
        raise HTTPException(422, "Choose a password different from the current one")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    await service.end_sessions(s, user.id)
    _set_cookies(resp, await service.issue(s, user, *_client(req)))
    await audit(s, req, actor_id=user.id, action="password_change", entity_type="user", entity_id=user.id)  # fmt: skip
    await s.commit()


@router.get("/me", response_model=MeOut)
async def me(user: CurrentUser, s: Session) -> MeOut:
    return MeOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        timezone=user.timezone,
        roles=await service.get_roles(s, user.id),
        must_change_password=user.must_change_password,
    )
