"""RBAC matrix: every protected route x every role. Add a row for each new endpoint."""

import uuid
from typing import Any

import pytest
from httpx import AsyncClient

from tests.conftest import UserFactory

ROLES = ["viewer", "monitor", "engineer", "lead", "admin"]
# (method, path template, json body, minimum role that gets through)
ROUTES = [
    ("GET", "/api/v1/auth/me", None, "viewer"),
    ("GET", "/api/v1/users", None, "viewer"),
    ("GET", "/api/v1/users/{other}", None, "viewer"),
    ("POST", "/api/v1/users/invite", {"email": "{rand}@example.com", "full_name": "N"}, "admin"),
    ("PATCH", "/api/v1/users/{other}", {"full_name": "Renamed"}, "admin"),
    ("PUT", "/api/v1/users/{other}/roles", {"roles": ["monitor"]}, "admin"),
    ("POST", "/api/v1/users/{other}/reset-password", None, "admin"),
]
RANK = {r: i for i, r in enumerate(ROLES)}


@pytest.mark.parametrize("method,path,body,minimum", ROUTES)
async def test_unauthenticated_is_401(
    client: AsyncClient, method: str, path: str, body: dict[str, Any] | None, minimum: str
) -> None:
    r = await client.request(method, path.format(other=uuid.uuid4()), json=body)
    assert r.status_code == 401


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("method,path,body,minimum", ROUTES)
async def test_matrix(
    client: AsyncClient,
    make_user: UserFactory,
    role: str,
    method: str,
    path: str,
    body: dict[str, Any] | None,
    minimum: str,
) -> None:
    actor = await make_user(role)
    other = await make_user("viewer")
    await client.post(
        "/api/v1/auth/login", json={"email": actor.email, "password": make_user.password}
    )
    fill = {"other": other.id, "rand": uuid.uuid4().hex[:8]}
    payload = {
        k: v.format(**fill) if isinstance(v, str) else v for k, v in (body or {}).items()
    } or None
    r = await client.request(method, path.format(**fill), json=payload)
    if RANK[role] >= RANK[minimum]:
        assert r.status_code < 300, r.text
    else:
        assert r.status_code == 403


async def _login(client: AsyncClient, f: UserFactory, *roles: str):  # type: ignore[no-untyped-def]
    u = await f(*roles)
    await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})
    return u


async def test_invite_returns_working_temp_password(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await _login(client, make_user, "admin")
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post(
        "/api/v1/users/invite", json={"email": email, "full_name": "New", "roles": ["monitor"]}
    )
    assert r.status_code == 201 and r.json()["roles"] == ["monitor"]
    client.cookies.clear()
    ok = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": r.json()["temporary_password"]}
    )
    assert ok.status_code == 200


async def test_duplicate_invite_is_409(client: AsyncClient, make_user: UserFactory) -> None:
    admin = await _login(client, make_user, "admin")
    r = await client.post("/api/v1/users/invite", json={"email": admin.email, "full_name": "Dup"})
    assert r.status_code == 409


async def test_admin_cannot_demote_or_deactivate_self(
    client: AsyncClient, make_user: UserFactory
) -> None:
    admin = await _login(client, make_user, "admin")
    assert (
        await client.put(f"/api/v1/users/{admin.id}/roles", json={"roles": ["viewer"]})
    ).status_code == 409
    assert (
        await client.patch(f"/api/v1/users/{admin.id}", json={"is_active": False})
    ).status_code == 409


async def test_deactivated_user_loses_access(client: AsyncClient, make_user: UserFactory) -> None:
    victim = await make_user("monitor")
    await _login(client, make_user, "admin")
    assert (
        await client.patch(f"/api/v1/users/{victim.id}", json={"is_active": False})
    ).status_code == 200
    client.cookies.clear()
    r = await client.post(
        "/api/v1/auth/login", json={"email": victim.email, "password": make_user.password}
    )
    assert r.status_code == 401
