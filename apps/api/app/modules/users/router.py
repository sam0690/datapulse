import secrets
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.rbac import AdminUser, require_role
from app.core.security import hash_password
from app.modules.auth.deps import CurrentUser, Session
from app.modules.auth.service import end_sessions
from app.modules.shifts.models import ShiftAssignment
from app.modules.users.models import RefreshToken, Role, User, UserRole
from app.modules.users.schemas import InviteIn, InviteOut, RolesIn, UserOut, UserPatch

router = APIRouter(prefix="/users", tags=["users"])
Admin = Depends(require_role("admin"))


async def _out(s: AsyncSession, u: User) -> UserOut:
    names = (
        await s.scalars(
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == u.id)
        )
    ).all()
    return UserOut(
        id=u.id, email=u.email, username=u.username, full_name=u.full_name, timezone=u.timezone,
        is_active=u.is_active, roles=sorted(names),
    )  # fmt: skip


async def _set_roles(s: AsyncSession, user_id: uuid.UUID, names: Sequence[str]) -> None:
    await s.execute(delete(UserRole).where(UserRole.user_id == user_id))
    ids = (await s.scalars(select(Role.id).where(Role.name.in_(set(names))))).all()
    s.add_all(UserRole(user_id=user_id, role_id=i) for i in ids)


async def _get(s: AsyncSession, user_id: uuid.UUID) -> User:
    u = await s.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    return u


@router.get("", response_model=list[UserOut])
async def list_users(
    s: Session,
    _: CurrentUser,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=100_000),
) -> list[UserOut]:
    # ponytail: offset paging; a team has tens of users. Switch to cursor if that changes.
    rows = await s.scalars(
        select(User).order_by(User.full_name, User.id).limit(limit).offset(offset)
    )
    return [await _out(s, u) for u in rows]


@router.get("/{user_id}", response_model=UserOut)
async def get_user(user_id: uuid.UUID, s: Session, _: CurrentUser) -> UserOut:
    return await _out(s, await _get(s, user_id))


@router.post("/invite", response_model=InviteOut, status_code=201, dependencies=[Admin])
async def invite(body: InviteIn, s: Session, request: Request, me: AdminUser) -> InviteOut:
    password = secrets.token_urlsafe(12)
    u = User(
        id=uuid.uuid4(), email=body.email, username=body.username or None, full_name=body.full_name,
        password_hash=hash_password(password), must_change_password=True,
    )  # fmt: skip
    s.add(u)
    try:
        await s.flush()
    except IntegrityError as e:
        taken = "Username" if "users_username_key" in str(e.orig) else "Email"
        raise HTTPException(409, f"{taken} already registered") from None
    await _set_roles(s, u.id, body.roles)
    await audit(s, request, actor_id=me.id, action="create", entity_type="user", entity_id=u.id,
                after={"email": u.email, "username": u.username, "roles": body.roles})  # fmt: skip
    await s.commit()
    return InviteOut(**(await _out(s, u)).model_dump(), temporary_password=password)


@router.post("/{user_id}/reset-password", response_model=InviteOut, dependencies=[Admin])
async def reset_password(
    user_id: uuid.UUID, s: Session, request: Request, me: AdminUser
) -> InviteOut:
    u = await _get(s, user_id)
    if u.id == me.id:
        raise HTTPException(409, "Use Change password for your own account")
    password = secrets.token_urlsafe(12)
    u.password_hash = hash_password(password)
    u.must_change_password = True
    await end_sessions(s, u.id)
    await audit(s, request, actor_id=me.id, action="password_reset", entity_type="user", entity_id=u.id)  # fmt: skip
    await s.commit()
    await s.refresh(u)
    return InviteOut(**(await _out(s, u)).model_dump(), temporary_password=password)


@router.patch("/{user_id}", response_model=UserOut)
async def patch_user(
    user_id: uuid.UUID, body: UserPatch, s: Session, request: Request, me: AdminUser
) -> UserOut:
    u = await _get(s, user_id)
    data = body.model_dump(exclude_unset=True, exclude_none=True)  # only username can be cleared
    if "username" in data:
        data["username"] = data["username"] or None
    if "timezone" in data:
        try:
            ZoneInfo(data["timezone"])
        except (ZoneInfoNotFoundError, ValueError, TypeError, OSError):
            raise HTTPException(422, "Unknown IANA timezone") from None
    if data.get("is_active") is False:
        if u.id == me.id:
            raise HTTPException(409, "You cannot deactivate yourself")
        await s.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == u.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )
    before = {k: getattr(u, k) for k in data}
    for k, v in data.items():
        setattr(u, k, v)
    try:
        await s.flush()
    except IntegrityError:
        raise HTTPException(409, "Username already registered") from None
    await audit(s, request, actor_id=me.id, action="update", entity_type="user", entity_id=u.id,
                before=before, after=data)  # fmt: skip
    await s.commit()
    return await _out(s, u)


@router.delete("/{user_id}", status_code=204)
async def delete_user(user_id: uuid.UUID, s: Session, request: Request, me: AdminUser) -> None:
    u = await _get(s, user_id)
    if u.id == me.id:
        raise HTTPException(409, "You cannot delete yourself")
    before = {"email": u.email, "full_name": u.full_name, "roles": (await _out(s, u)).roles}
    await s.execute(delete(ShiftAssignment).where(ShiftAssignment.user_id == u.id))
    try:
        # roles, sessions and notifications cascade; anything else that names them blocks it
        await s.execute(delete(User).where(User.id == u.id))
    except IntegrityError:
        raise HTTPException(409, "This user has history. Deactivate them instead.") from None
    await audit(s, request, actor_id=me.id, action="delete", entity_type="user", entity_id=user_id,
                before=before)  # fmt: skip
    await s.commit()


@router.put("/{user_id}/roles", response_model=UserOut)
async def put_roles(
    user_id: uuid.UUID, body: RolesIn, s: Session, request: Request, me: AdminUser
) -> UserOut:
    u = await _get(s, user_id)
    if u.id == me.id and "admin" not in body.roles:
        raise HTTPException(409, "You cannot remove your own admin role")
    before = (await _out(s, u)).roles
    await _set_roles(s, u.id, body.roles)
    await audit(s, request, actor_id=me.id, action="role_change", entity_type="user", entity_id=u.id,
                before={"roles": before}, after={"roles": body.roles})  # fmt: skip
    await s.commit()
    return await _out(s, u)
