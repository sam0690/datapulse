from httpx import AsyncClient

from tests.conftest import UserFactory

LOGIN = "/api/v1/auth/login"


async def login(client: AsyncClient, email: str, password: str):  # type: ignore[no-untyped-def]
    return await client.post(LOGIN, json={"email": email, "password": password})


async def test_login_sets_httponly_cookies_and_me_works(
    client: AsyncClient, make_user: UserFactory
) -> None:
    u = await make_user("monitor")
    r = await login(client, u.email, make_user.password)
    assert r.status_code == 200
    set_cookie = " ".join(r.headers.get_list("set-cookie")).lower()
    assert "dp_access=" in set_cookie and "dp_refresh=" in set_cookie
    assert set_cookie.count("httponly") == 2 and "samesite=lax" in set_cookie
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == u.email and me.json()["roles"] == ["monitor"]


async def test_wrong_password_and_unknown_user_look_identical(
    client: AsyncClient, make_user: UserFactory
) -> None:
    u = await make_user("monitor")
    a = await login(client, u.email, "nope")
    b = await login(client, "ghost@example.com", "nope")
    assert a.status_code == b.status_code == 401
    assert a.json()["detail"] == b.json()["detail"]


async def test_inactive_user_cannot_login(client: AsyncClient, make_user: UserFactory) -> None:
    u = await make_user("monitor", active=False)
    assert (await login(client, u.email, make_user.password)).status_code == 401


async def test_me_requires_auth(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_refresh_rotates_and_old_token_is_dead(
    client: AsyncClient, make_user: UserFactory
) -> None:
    u = await make_user("monitor")
    await login(client, u.email, make_user.password)
    old = client.cookies["dp_refresh"]
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 200
    assert client.cookies["dp_refresh"] != old
    # replaying the rotated-out token fails...
    client.cookies.set("dp_refresh", old, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


async def test_refresh_token_reuse_revokes_whole_family(
    client: AsyncClient, make_user: UserFactory
) -> None:
    u = await make_user("monitor")
    await login(client, u.email, make_user.password)
    old = client.cookies["dp_refresh"]
    await client.post("/api/v1/auth/refresh")
    newest = client.cookies["dp_refresh"]
    client.cookies.set("dp_refresh", old, path="/api/v1/auth")
    await client.post("/api/v1/auth/refresh")  # reuse -> theft signal
    client.cookies.set("dp_refresh", newest, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


async def test_logout_revokes_refresh_and_clears_cookies(
    client: AsyncClient, make_user: UserFactory
) -> None:
    u = await make_user("monitor")
    await login(client, u.email, make_user.password)
    tok = client.cookies["dp_refresh"]
    assert (await client.post("/api/v1/auth/logout")).status_code == 204
    client.cookies.set("dp_refresh", tok, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401
