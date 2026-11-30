"""Persistence models for invitations and server-side user sessions."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ENUM
from sqlmodel import Field, SQLModel

from .base import CreatedAtMixin
from .enums import UserRole


class Invitation(CreatedAtMixin, table=True):
    """One-time invitation with a target role and optional redemption history."""

    __tablename__ = "invitations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="invitations_created_by_fk",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["used_by"],
            ["users.id"],
            name="invitations_used_by_fk",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("token_hash", name="invitations_token_hash_key"),
        CheckConstraint(
            "token_hash ~ '^[0-9a-f]{64}$'", name="invitations_token_hash_format"
        ),
        CheckConstraint("expires_at > created_at", name="invitations_expiry"),
        CheckConstraint(
            "(used_at IS NULL) = (used_by IS NULL)", name="invitations_used_pair"
        ),
        CheckConstraint(
            "used_at IS NULL OR revoked_at IS NULL", name="invitations_used_or_revoked"
        ),
        CheckConstraint("used_at >= created_at", name="invitations_used_time"),
        CheckConstraint("revoked_at >= created_at", name="invitations_revoked_time"),
        Index("idx_invitations_expires_at", "expires_at"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    token_hash: str = Field(max_length=64)
    role: UserRole = Field(
        sa_type=ENUM(
            UserRole,
            values_callable=lambda roles: [role.value for role in roles],
            name="userrole",
            create_type=False,
        )
    )
    created_by: int | None = None
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    used_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    used_by: int | None = None
    revoked_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class InvitationOps(SQLModel, table=True):
    """Explicit assignment of an existing OPS passport to an invitation."""

    __tablename__ = "invitation_ops"
    __table_args__ = (
        ForeignKeyConstraint(
            ["invitation_id"],
            ["invitations.id"],
            name="invitation_ops_invitation_fk",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["ops_index"],
            ["ops_passports.ops_index"],
            name="invitation_ops_passport_fk",
            ondelete="RESTRICT",
        ),
        Index("idx_invitation_ops_ops_index", "ops_index"),
    )

    invitation_id: UUID = Field(primary_key=True)
    ops_index: str = Field(primary_key=True, max_length=6)


class InvitationRegion(SQLModel, table=True):
    """Regional scope for managing OPS, independent of passport assignments."""

    __tablename__ = "invitation_regions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["invitation_id"],
            ["invitations.id"],
            name="invitation_regions_invitation_fk",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["region_id"],
            ["regions.id"],
            name="invitation_regions_region_fk",
            ondelete="RESTRICT",
        ),
        Index("idx_invitation_regions_region_id", "region_id"),
    )

    invitation_id: UUID = Field(primary_key=True)
    region_id: int = Field(primary_key=True)


class UserSession(CreatedAtMixin, table=True):
    """Server-side session identified by the hash of its opaque token."""

    __tablename__ = "user_sessions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="user_sessions_user_fk",
            ondelete="CASCADE",
        ),
        UniqueConstraint("token_hash", name="user_sessions_token_hash_key"),
        CheckConstraint(
            "token_hash ~ '^[0-9a-f]{64}$'", name="user_sessions_token_hash_format"
        ),
        CheckConstraint("expires_at > created_at", name="user_sessions_expiry"),
        CheckConstraint("revoked_at >= created_at", name="user_sessions_revoked_time"),
        Index("idx_user_sessions_user_id", "user_id"),
        Index("idx_user_sessions_expires_at", "expires_at"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: int
    token_hash: str = Field(max_length=64)
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    revoked_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
