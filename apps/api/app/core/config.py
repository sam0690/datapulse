from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # ponytail: .env lives at repo root; real env vars override it.
    model_config = SettingsConfigDict(env_file="../../.env", extra="ignore")

    database_url: str = "postgresql+asyncpg://datapulse:datapulse@localhost:5433/datapulse"
    redis_url: str = "redis://localhost:6379/0"
    log_level: str = "INFO"
    environment: str = "development"  # "production" turns on the startup checks below

    # Similar-incident ranking weights (PRD §9.2). Tune from incident_links.similarity_score.
    similar_w_exact: float = 0.5
    similar_w_trgm: float = 0.3
    similar_w_fts: float = 0.1
    similar_w_pipeline: float = 0.1

    storage_endpoint_url: str = "http://localhost:9000"
    storage_region: str | None = (
        None  # B2: the region in the endpoint, e.g. eu-central-003; derived when empty
    )
    storage_access_key_id: str = "minioadmin"
    storage_secret_access_key: str = "minioadmin"
    storage_bucket_attachments: str = "datapulse-attachments-dev"
    storage_bucket_exports: str = "datapulse-exports-dev"
    storage_key_prefix: str = (
        ""  # folder inside the bucket, e.g. datapulse/ when the bucket is shared
    )

    clamd_host: str | None = None  # set in prod; None skips virus scanning (dev)
    clamd_port: int = 3310

    # ponytail: HS256 shared secret, one service signs and verifies. Move to EdDSA + kid
    # rotation (PRD §12) when a second service needs to verify tokens.
    jwt_secret: str = "dev-only-change-me-dev-only-change-me"
    access_ttl_minutes: int = 15
    refresh_ttl_days: int = 7
    cookie_secure: bool = False  # true behind TLS (prod)

    # Shift sync from the roster app. Off while the username is empty.
    roster_url: str = "https://roster.techspherex.online"
    roster_username: str = ""
    roster_password: str = ""


def check_production(cfg: "Settings") -> None:
    """Refuse to start in production with a dev secret or cookies that travel over plain HTTP."""
    if cfg.environment != "production":
        return
    if cfg.jwt_secret.startswith("dev-only") or len(cfg.jwt_secret) < 32:
        raise RuntimeError(
            "JWT_SECRET must be set to a random value of 32+ characters in production"
        )
    if not cfg.cookie_secure:
        raise RuntimeError("COOKIE_SECURE must be true in production")
    if cfg.storage_access_key_id == "minioadmin":
        raise RuntimeError("STORAGE_ACCESS_KEY_ID still has the dev default")


@lru_cache
def get_settings() -> Settings:
    return Settings()
