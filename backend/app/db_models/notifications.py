"""Уведомления и аудит изменений."""

from datetime import datetime
from typing import Optional

from sqlalchemy import ARRAY, CheckConstraint, Column, Index, Text, text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlmodel import Field, SQLModel

from .base import enum_type, timestamp_field
from .enums import AuditAction, NotificationType, UserRole


class Notification(SQLModel, table=True):
    """Напоминания: просрочка поверок, аномалии, дедлайны ТОиР, расхождения."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint("priority BETWEEN 1 AND 5"),
        Index("idx_notifications_user", "user_id", "is_read", "created_at"),
        Index("idx_notifications_ops", "ops_index", "is_read"),
        Index("idx_notifications_type", "type", "created_at"),
        Index(
            "idx_notifications_unread",
            "user_id",
            "created_at",
            postgresql_where=text("is_read = FALSE"),
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(
        default=None, foreign_key="users.id", ondelete="SET NULL"
    )
    target_role: Optional[UserRole] = Field(
        default=None,
        sa_type=enum_type(UserRole, "userrole"),
    )
    ops_index: Optional[str] = Field(
        default=None, foreign_key="ops_passports.ops_index", ondelete="SET NULL"
    )
    type: NotificationType = Field(
        sa_type=enum_type(NotificationType, "notificationtype"),
    )
    title: str
    message: Optional[str] = None
    priority: int = Field(default=1, ge=1, le=5)
    is_read: bool = False
    read_at: Optional[datetime] = None
    related_entity_type: Optional[str] = Field(default=None, max_length=50)
    related_entity_id: Optional[int] = None
    created_at: datetime | None = timestamp_field()


class AuditLog(SQLModel, table=True):
    """Таблица для записей об изменениях и их авторах."""

    __tablename__ = "audit_log"
    __table_args__ = (
        CheckConstraint("action IN ('INSERT', 'UPDATE', 'DELETE')"),
        Index("idx_audit_user", "user_id", "created_at"),
        Index("idx_audit_entity", "entity_type", "entity_id", "created_at"),
        Index("idx_audit_action", "action", "created_at"),
        Index("idx_audit_time", "created_at"),
        Index("idx_audit_changed_fields", "changed_fields", postgresql_using="gin"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(
        default=None, foreign_key="users.id", ondelete="SET NULL"
    )
    username: Optional[str] = Field(default=None, max_length=100)
    # INET — специальный тип PostgreSQL для IP-адресов
    ip_address: Optional[str] = Field(
        default=None,
        sa_column=Column(INET),
    )
    entity_type: str = Field(max_length=50)
    entity_id: str = Field(max_length=100)
    action: AuditAction = Field(
        sa_type=enum_type(AuditAction, "auditaction"),
    )
    # JSONB для предыдущих и новых значений.
    old_values: Optional[dict] = Field(
        default=None,
        sa_column=Column(JSONB),
    )
    new_values: Optional[dict] = Field(
        default=None,
        sa_column=Column(JSONB),
    )
    # Имена изменённых полей.
    changed_fields: Optional[list[str]] = Field(
        default=None,
        sa_column=Column(ARRAY(Text)),
    )
    created_at: datetime | None = timestamp_field()
