from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.service import AuthError, decode_access_token
from app.modules.users.models import User

Session = Annotated[AsyncSession, Depends(get_session)]


# all a user holding a temporary password may call (refresh and logout do not come through here)
TEMPORARY_PASSWORD_PATHS = {"/api/v1/auth/me", "/api/v1/auth/password"}


async def get_current_user(
    request: Request, s: Session, dp_access: Annotated[str | None, Cookie()] = None
) -> User:
    if not dp_access:
        raise HTTPException(401, "Not authenticated")
    try:
        user = await s.get(User, decode_access_token(dp_access))
    except AuthError:
        raise HTTPException(401, "Not authenticated") from None
    if user is None or not user.is_active:
        raise HTTPException(401, "Not authenticated")
    if user.must_change_password and request.url.path not in TEMPORARY_PASSWORD_PATHS:
        raise HTTPException(403, "Password change required")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
