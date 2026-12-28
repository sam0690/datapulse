"""Signing in to DataPulse with a roster username. The roster itself is faked."""

import uuid

import pytest
from httpx import AsyncClient

from app.core.roster import RosterRejected, RosterUnavailable
from app.modules.auth import service
from tests.conftest import UserFactory
from tests.test_auth import login

ROSTER_PASSWORD = "roster password"


class FakeRoster:
    def __init__(self) -> None:
        self.asked: list[str] = []
        self.down = False

    def __call__(self, base: str, username: str, password: str, timeout: float) -> None:
        self.asked.append(username)
        if self.down:
            raise RosterUnavailable
        if password != ROSTER_PASSWORD:
            raise RosterRejected


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeRoster:
    f = FakeRoster()
    monkeypatch.setattr(service, "sign_in", f)
    return f


async def as_admin(client: AsyncClient, make_user: UserFactory) -> None:
    admin = await make_user("admin")
    assert (await login(client, admin.email, make_user.password)).status_code == 200


async def linked(client: AsyncClient, make_user: UserFactory) -> tuple[str, str, str]:
    """(id, email, roster username) of a monitor. Leaves the client signed out."""
    u, name = await make_user("monitor"), f"Ann_{uuid.uuid4().hex[:8]}"
    await as_admin(client, make_user)
    r = await client.patch(f"/api/v1/users/{u.id}", json={"username": f" {name} "})
    assert r.status_code == 200 and r.json()["username"] == name, r.text
    client.cookies.clear()
    return str(u.id), u.email, name


async def test_roster_login(client: AsyncClient, make_user: UserFactory, fake: FakeRoster) -> None:
    uid, email, name = await linked(client, make_user)
    assert (await login(client, name.lower(), ROSTER_PASSWORD)).status_code == 200
    assert fake.asked == [name]  # the stored spelling
    assert (await client.get("/api/v1/auth/me")).json()["id"] == uid
    assert (await login(client, name, make_user.password)).status_code == 401

    # the email login still works and never reaches the roster
    fake.asked.clear()
    assert (await login(client, email, make_user.password)).status_code == 200
    assert (await login(client, email, ROSTER_PASSWORD)).status_code == 401
    assert fake.asked == []


async def test_unknown_and_inactive_never_reach_the_roster(
    client: AsyncClient, make_user: UserFactory, fake: FakeRoster
) -> None:
    uid, _, name = await linked(client, make_user)
    await as_admin(client, make_user)
    await client.patch(f"/api/v1/users/{uid}", json={"is_active": False})
    for who in (name, "nobody", " "):
        assert (await login(client, who, ROSTER_PASSWORD)).status_code == 401
    assert fake.asked == []


async def test_outage_is_not_a_wrong_password_and_locks_nobody_out(
    client: AsyncClient, make_user: UserFactory, fake: FakeRoster
) -> None:
    _, _, name = await linked(client, make_user)
    fake.down = True
    for _ in range(service.ROSTER_ATTEMPTS + 1):
        assert (await login(client, name, ROSTER_PASSWORD)).status_code == 503
    fake.down = False
    assert (await login(client, name, ROSTER_PASSWORD)).status_code == 200


async def test_guessing_is_limited(
    client: AsyncClient, make_user: UserFactory, fake: FakeRoster
) -> None:
    _, email, name = await linked(client, make_user)
    for _ in range(service.ROSTER_ATTEMPTS - 1):
        assert (await login(client, name, "guess")).status_code == 401
    assert (await login(client, name, ROSTER_PASSWORD)).status_code == 200  # starts over
    for _ in range(service.ROSTER_ATTEMPTS):
        assert (await login(client, name, "guess")).status_code == 401
    fake.asked.clear()
    assert (await login(client, name.upper(), ROSTER_PASSWORD)).status_code == 429
    assert fake.asked == []
    assert (await login(client, email, make_user.password)).status_code == 200


async def test_roster_login_replaces_the_temporary_password(
    client: AsyncClient, make_user: UserFactory, fake: FakeRoster
) -> None:
    await as_admin(client, make_user)
    tag = uuid.uuid4().hex[:8]
    body = {"email": f"{tag}@example.com", "full_name": "New", "username": tag}
    r = await client.post("/api/v1/users/invite", json=body)
    assert r.status_code == 201 and r.json()["username"] == tag, r.text
    client.cookies.clear()
    assert (await login(client, tag, ROSTER_PASSWORD)).status_code == 200
    assert (await client.get("/api/v1/users")).status_code == 200  # no forced password change
    assert (await login(client, body["email"], r.json()["temporary_password"])).status_code == 401


async def test_username_is_unique_and_can_be_removed(
    client: AsyncClient, make_user: UserFactory, fake: FakeRoster
) -> None:
    uid, _, name = await linked(client, make_user)
    other = await make_user("monitor")
    await as_admin(client, make_user)
    url = f"/api/v1/users/{other.id}"
    r = await client.patch(url, json={"username": name.upper()})
    assert r.status_code == 409 and "Username" in r.json()["detail"]
    invite = {"email": f"{uuid.uuid4().hex}@example.com", "full_name": "N", "username": name}
    r = await client.post("/api/v1/users/invite", json=invite)
    assert r.status_code == 409 and "Username" in r.json()["detail"]
    r = await client.post(
        "/api/v1/users/invite", json={**invite, "email": other.email, "username": ""}
    )
    assert r.status_code == 409 and "Email" in r.json()["detail"]
    assert (await client.patch(url, json={"username": "a@b.co"})).status_code == 422

    for u in (uid, other.id):  # two people without a username do not collide
        r = await client.patch(f"/api/v1/users/{u}", json={"username": ""})
        assert r.status_code == 200 and r.json()["username"] is None
    assert (await login(client, name, ROSTER_PASSWORD)).status_code == 401
