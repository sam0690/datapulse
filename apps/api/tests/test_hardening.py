"""Found by Schemathesis (not_a_server_error): each of these used to be an HTTP 500."""

from typing import Any

from httpx import AsyncClient

from tests.conftest import UserFactory

API = "/api/v1"


async def login(client: AsyncClient, f: UserFactory, *roles: str) -> Any:
    u = await f(*roles)
    await client.post(f"{API}/auth/login", json={"email": u.email, "password": f.password})
    return u


async def test_nul_bytes_are_a_client_error_everywhere(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "admin")
    assert (await client.get(f"{API}/incidents", params={"q": "a\x00b"})).status_code == 422
    assert (await client.get(f"{API}/handovers", params={"q": "a\x00b"})).status_code == 422
    assert (
        await client.get(f"{API}/admin/audit-log", params={"action": "x\x00"})
    ).status_code == 422
    assert (
        await client.post(
            f"{API}/assets", json={"system": "s\x00", "name": "n", "asset_type": "table"}
        )
    ).status_code == 422
    assert (
        await client.post(f"{API}/boards", json={"key_prefix": "ZZ", "name": "a\x00"})
    ).status_code in (403, 422)


async def test_numbers_out_of_range_are_rejected(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "admin")
    assert (await client.get(f"{API}/users", params={"limit": -5})).status_code == 422
    assert (await client.get(f"{API}/users", params={"offset": -1})).status_code == 422
    assert (await client.get(f"{API}/admin/audit-log", params={"before": 2**70})).status_code == 422
    assert (
        await client.patch(f"{API}/admin/cause-categories/-560473", json={"is_active": False})
    ).status_code == 422
    assert (
        await client.patch(f"{API}/admin/cause-categories/99999999", json={"is_active": False})
    ).status_code == 422


async def test_patching_a_user_with_null_fields_changes_nothing(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "admin")
    other = await make_user("monitor")
    r = await client.patch(f"{API}/users/{other.id}", json={"is_active": None, "full_name": None})
    assert r.status_code == 200 and r.json()["is_active"] is True


async def test_unknown_references_and_long_timezones_are_client_errors(
    client: AsyncClient, make_user: UserFactory
) -> None:
    import uuid

    await login(client, make_user, "admin")
    r = await client.post(
        f"{API}/assets",
        json={
            "system": "s",
            "name": f"n{uuid.uuid4().hex[:6]}",
            "asset_type": "table",
            "owner_team_id": str(uuid.uuid4()),
        },
    )
    assert r.status_code == 422
    other = await make_user("monitor")
    assert (
        await client.patch(f"{API}/users/{other.id}", json={"timezone": "a" * 400})
    ).status_code == 422
