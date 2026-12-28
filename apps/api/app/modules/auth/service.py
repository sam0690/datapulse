import asyncio
import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.redis import redis_client
from app.core.roster import RosterRejected, RosterUnavailable, sign_in
from app.core.security import hash_password, verify_password
from app.modules.users.models import RefreshToken, Role, User, UserRole

# Verified against when the email is unknown so both failures cost the same.
_DUMMY_HASH = hash_password("timing-equaliser")

ROSTER_TIMEOUT = 5
ROSTER_ATTEMPTS = 10
ROSTER_WINDOW = 15 * 60


class AuthError(Exception):
    pass


class TooManyAttempts(Exception):
    pass


@dataclass
class Tokens:
    access: str
    refresh: str


def _sha(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def make_access_token(user_id: uuid.UUID) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    claims = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=s.access_ttl_minutes)}
    return jwt.encode(claims, s.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> uuid.UUID:
    try:
        claims = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
        return uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as e:
        raise AuthError("invalid token") from e


async def get_roles(s: AsyncSession, user_id: uuid.UUID) -> list[str]:
    q = (
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id)
    )
    return sorted((await s.scalars(q)).all())


async def _authenticate_roster(s: AsyncSession, username: str, password: str) -> User:
    """The roster app checks the password. It is never stored here."""
    user = await s.scalar(select(User).where(User.username == username, User.is_active))
    if user is None or user.username is None:  # unknown here: the roster is not asked
        verify_password(password, _DUMMY_HASH)
        raise AuthError("invalid credentials")
    # Guesses reach the roster from our address; a block there would stop the shift sync too.
    # Counted before the check so that parallel guesses cannot slip past the limit.
    key = f"roster-login:{user.id}"
    async with redis_client.pipeline(transaction=True) as p:
        p.incr(key)
        p.expire(key, ROSTER_WINDOW, nx=True)
        attempts, _ = await p.execute()
    if attempts > ROSTER_ATTEMPTS:
        raise TooManyAttempts
    try:
        # the stored spelling: usernames are case-sensitive in the roster, not here
        await asyncio.to_thread(
            sign_in, get_settings().roster_url, user.username, password, ROSTER_TIMEOUT
        )
    except RosterRejected:
        raise AuthError("invalid credentials") from None
    except RosterUnavailable:
        await redis_client.decr(key)  # not a guess: an outage must not lock anyone out
        raise
    await redis_client.delete(key)
    if user.must_change_password:
        # They proved who they are without the temporary password, so it must stop working.
        user.password_hash = None
        user.must_change_password = False
    user.last_login_at = datetime.now(UTC)
    return user


async def authenticate(s: AsyncSession, email: str, password: str) -> User:
    if "@" not in email:
        return await _authenticate_roster(s, email.strip(), password)
    user = await s.scalar(select(User).where(User.email == email))
    ok = verify_password(
        password, user.password_hash if user and user.password_hash else _DUMMY_HASH
    )
    if not (user and ok and user.is_active):
        raise AuthError("invalid credentials")
    user.last_login_at = datetime.now(UTC)
    return user


async def issue(s: AsyncSession, user: User, user_agent: str | None, ip: str | None) -> Tokens:
    raw = secrets.token_urlsafe(48)
    s.add(
        RefreshToken(
            id=uuid.uuid4(),
            user_id=user.id,
            token_hash=_sha(raw),
            expires_at=datetime.now(UTC) + timedelta(days=get_settings().refresh_ttl_days),
            user_agent=user_agent,
            ip=ip,
        )
    )
    return Tokens(access=make_access_token(user.id), refresh=raw)


async def _revoke_all(s: AsyncSession, user_id: uuid.UUID) -> None:
    await s.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


async def end_sessions(s: AsyncSession, user_id: uuid.UUID) -> None:
    """For a password change or reset. Delete, not revoke: a revoked token that comes back counts
    as theft and would end the new session too."""
    await s.execute(delete(RefreshToken).where(RefreshToken.user_id == user_id))


async def rotate(s: AsyncSession, raw: str, user_agent: str | None, ip: str | None) -> Tokens:
    tok = await s.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == _sha(raw)).with_for_update()
    )
    if tok is None:
        raise AuthError("invalid refresh token")
    if tok.revoked_at is not None:
        await _revoke_all(s, tok.user_id)  # reuse of a rotated token: assume theft
        await s.commit()
        raise AuthError("refresh token reuse")
    user = await s.get(User, tok.user_id)
    if tok.expires_at < datetime.now(UTC) or user is None or not user.is_active:
        raise AuthError("expired")
    tok.revoked_at = datetime.now(UTC)
    return await issue(s, user, user_agent, ip)


async def revoke(s: AsyncSession, raw: str) -> None:
    await s.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == _sha(raw), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
