import pytest

from app.core.config import Settings, check_production

GOOD = {
    "environment": "production",
    "jwt_secret": "x" * 40,
    "cookie_secure": True,
    "storage_access_key_id": "real-key",
}


def test_dev_is_never_blocked() -> None:
    check_production(Settings())


def test_production_accepts_real_settings() -> None:
    check_production(Settings(**GOOD))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "bad",
    [
        {"jwt_secret": "dev-only-change-me-dev-only-change-me"},
        {"jwt_secret": "short"},
        {"cookie_secure": False},
        {"storage_access_key_id": "minioadmin"},
    ],
)
def test_production_refuses_unsafe_settings(bad: dict[str, object]) -> None:
    with pytest.raises(RuntimeError):
        check_production(Settings(**{**GOOD, **bad}))  # type: ignore[arg-type]
