"""Настройки API и Alembic из окружения или backend/.env."""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: SecretStr | None = None
    database_echo: bool = False

    def postgres_url(self) -> URL | None:
        if self.database_url is None:
            return None
        url = make_url(self.database_url.get_secret_value())
        if url.drivername not in ("postgresql", "postgresql+asyncpg"):
            raise ValueError("DATABASE_URL должен указывать на PostgreSQL (asyncpg).")
        if "sslmode" in url.query:
            if "ssl" in url.query:
                raise ValueError("В DATABASE_URL укажите только один параметр: ssl или sslmode.")
            url = url.update_query_dict({"ssl": url.query["sslmode"]}).difference_update_query(
                ("sslmode",)
            )
        return url.set(drivername="postgresql+asyncpg")
