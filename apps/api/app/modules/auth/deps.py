from typing import Annotated

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.service import AuthError, decode_access_token
from app.modules.users.models import User

Session = Annotated[AsyncSession, Depends(get_session)]


async def get_current_user(s: Session, dp_access: Annotated[str | None, Cookie()] = None) -> User:
    if not dp_access:
        raise HTTPException(401, "Not authenticated")
    try:
        user = await s.get(User, decode_access_token(dp_access))
    except AuthError:
        raise HTTPException(401, "Not authenticated") from None
    if user is None or not user.is_active:
        raise HTTPException(401, "Not authenticated")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
