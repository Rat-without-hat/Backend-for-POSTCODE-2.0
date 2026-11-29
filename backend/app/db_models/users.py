"""Пользователи, роли, привязки к ОПС/регионам, API-токены, внешние ID."""

from datetime import datetime

from sqlalchemy import CheckConstraint, Index, text
from sqlmodel import Field, SQLModel

from .base import enum_type, timestamp_field
from .enums import UserRole


class User(SQLModel, table=True):
    """5 ролей из ТЗ. Привязка к ОПС/региону — через user_ops / user_regions."""

    __tablename__ = "users"

    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(max_length=100, unique=True)
    password_hash: str = Field(max_length=255)
    full_name: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=255)
    role: UserRole = Field(
        sa_type=enum_type(UserRole, "userrole"),
    )
    is_active: bool = True
    created_at: datetime | None = timestamp_field()
    last_login: datetime | None = None


class UserRegion(SQLModel, table=True):
    """Доступ регионального менеджера к регионам (M:N)."""

    __tablename__ = "user_regions"
    __table_args__ = (
        CheckConstraint("user_id IS NOT NULL"),
        Index("idx_user_regions_user", "user_id"),
    )

    user_id: int = Field(foreign_key="users.id", ondelete="CASCADE", primary_key=True)
    region_id: int = Field(
        foreign_key="regions.id", ondelete="CASCADE", primary_key=True
    )


class UserOps(SQLModel, table=True):
    """Доступ сотрудника/руководителя к конкретным ОПС (M:N)."""

    __tablename__ = "user_ops"
    __table_args__ = (
        Index("idx_user_ops_user", "user_id"),
        Index("idx_user_ops_ops", "ops_index"),
    )

    user_id: int = Field(foreign_key="users.id", ondelete="CASCADE", primary_key=True)
    ops_index: str = Field(
        foreign_key="ops_passports.ops_index", ondelete="CASCADE", primary_key=True
    )


class ApiToken(SQLModel, table=True):
    """Токены для открытого API (задел под 1С)."""

    __tablename__ = "api_tokens"
    __table_args__ = (
        Index(
            "idx_api_tokens_active", "is_active", postgresql_where=text("is_active = TRUE")
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=100)
    token_hash: str = Field(max_length=255, unique=True)
    scope: str = Field(max_length=50)
    expires_at: datetime | None = None
    last_used_at: datetime | None = None
    is_active: bool = True
    created_by: int | None = Field(default=None, foreign_key="users.id")
    created_at: datetime | None = timestamp_field()


class ExternalId(SQLModel, table=True):
    """Соответствие ID для интеграции с 1С / внешними системами."""

    __tablename__ = "external_ids"
    __table_args__ = (Index("idx_external_ids_entity", "entity_type", "entity_id"),)

    id: int | None = Field(default=None, primary_key=True)
    entity_type: str = Field(max_length=50)
    entity_id: str = Field(max_length=100)
    external_system: str = Field(max_length=50)
    external_id: str = Field(max_length=255)
    synced_at: datetime | None = timestamp_field()
