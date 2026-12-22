from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # ponytail: .env lives at repo root; real env vars override it.
    model_config = SettingsConfigDict(env_file="../../.env", extra="ignore")

    database_url: str = "postgresql+asyncpg://datapulse:datapulse@localhost:5433/datapulse"
    redis_url: str = "redis://localhost:6379/0"
    log_level: str = "INFO"

    storage_endpoint_url: str = "http://localhost:9000"
    storage_access_key_id: str = "minioadmin"
    storage_secret_access_key: str = "minioadmin"
    storage_bucket_attachments: str = "datapulse-attachments-dev"
    storage_bucket_exports: str = "datapulse-exports-dev"

    # ponytail: HS256 shared secret, one service signs and verifies. Move to EdDSA + kid
    # rotation (PRD §12) when a second service needs to verify tokens.
    jwt_secret: str = "dev-only-change-me-dev-only-change-me"
    access_ttl_minutes: int = 15
    refresh_ttl_days: int = 7
    cookie_secure: bool = False  # true behind TLS (prod)


@lru_cache
def get_settings() -> Settings:
    return Settings()
