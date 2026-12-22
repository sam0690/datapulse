from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.deps import Session, get_current_user
from app.modules.users.models import Role, User, UserRole

# ponytail: strict ladder. Lead >= Engineer >= Monitor >= Viewer, Admin on top.
# Resource rules ("engineer owns this pipeline") are checked in services, not here.
RANK = {"viewer": 1, "monitor": 2, "engineer": 3, "lead": 4, "admin": 5}


async def user_rank(s: AsyncSession, user: User) -> int:
    q = (
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user.id)
    )
    return max((RANK[n] for n in (await s.scalars(q)).all()), default=0)


def require_role(minimum: str) -> Callable[..., Awaitable[User]]:
    need = RANK[minimum]

    async def dep(s: Session, user: Annotated[User, Depends(get_current_user)]) -> User:
        if await user_rank(s, user) < need:
            raise HTTPException(403, f"Requires role: {minimum}")
        return user

    return dep


AdminUser = Annotated[User, Depends(require_role("admin"))]
