"""Фабрика асинхронного подключения API к PostgreSQL."""

from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


def create_database_engine(url: URL, *, echo: bool = False) -> AsyncEngine:
    return create_async_engine(
        url,
        echo=echo,
        hide_parameters=True,
        pool_pre_ping=True,
        isolation_level="READ COMMITTED",
    )
