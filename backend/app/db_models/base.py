"""Базовые миксины и хелперы для SQLModel-моделей."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Enum as SAEnum, func
from sqlmodel import Field, SQLModel


def enum_type(enum_cls: type[StrEnum], name: str) -> SAEnum:
    """Сохраняет объявленные значения ENUM, включая регистр."""
    return SAEnum(
        enum_cls,
        values_callable=lambda e: [item.value for item in e],
        native_enum=True,
        name=name,
    )


def timestamp_field():
    return Field(
        default=None,
        nullable=False,
        sa_type=DateTime(timezone=True),
        sa_column_kwargs={"server_default": func.now()},
    )


class TimestampMixin(SQLModel):
    """created_at / updated_at с таймзоной (TIMESTAMP WITH TIME ZONE)."""

    created_at: datetime | None = timestamp_field()
    updated_at: datetime | None = timestamp_field()


class CreatedAtMixin(SQLModel):
    """Только created_at (для таблиц без обновлений)."""

    created_at: datetime | None = timestamp_field()


class SoftDeleteMixin(SQLModel):
    """Мягкое удаление вместо физического (защита финансовой истории)."""

    is_archived: bool = False
    archived_at: datetime | None = None
    archived_by: int | None = None
