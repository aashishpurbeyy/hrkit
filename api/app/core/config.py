"""Application settings, loaded from environment variables or a `.env` file."""

from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET_KEY = "dev-only-insecure-secret-key-change-me-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_name: str = "HRKit API"
    app_version: str = "0.1.0"
    environment: str = Field(default="development", description="development | test | production")
    debug: bool = False
    api_prefix: str = "/api/v1"

    # Database: SQLite for local development.
    # PostgreSQL example: postgresql+psycopg://user:pass@localhost:5432/hrkit
    # SQL Server example: mssql+pyodbc://user:pass@host:1433/hrkit?driver=ODBC+Driver+18+for+SQL+Server
    database_url: str = "sqlite:///./hrkit.db"
    database_echo: bool = False

    # Authentication (JWT)
    secret_key: str = _DEV_SECRET_KEY
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # Simulated external services (DBS checks, bank account validation, Home Office right to work)
    external_services_mock: bool = True
    external_services_timeout_seconds: float = 5.0

    # CORS
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @model_validator(mode="after")
    def _check_production_secret(self) -> "Settings":
        if self.environment == "production" and self.secret_key == _DEV_SECRET_KEY:
            raise ValueError("SECRET_KEY must be set in production")
        return self

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith(("postgresql", "postgres"))


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
