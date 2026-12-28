"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Istanbul Digital Twin & Smart Municipality API"
    app_env: str = "development"
    log_level: str = "INFO"

    database_url: str = (
        "postgresql+asyncpg://istanbul:istanbul_secret@db:5432/istanbul_twin"
    )
    redis_url: str = "redis://redis:6379/0"
    ibb_ckan_base_url: str = "https://data.ibb.gov.tr/api/3"

    telemetry_interval_seconds: int = 5
    ibb_cache_ttl_seconds: int = 900

    @property
    def async_database_url(self) -> str:
        """Ensure SQLAlchemy asyncpg driver scheme is always used."""
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+asyncpg://", 1)
        if url.startswith("postgresql://") and "+asyncpg" not in url:
            return url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
