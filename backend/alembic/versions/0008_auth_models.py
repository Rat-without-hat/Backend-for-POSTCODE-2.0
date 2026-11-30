"""Add tables for invitations, their assignments, and user sessions."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

_userrole = postgresql.ENUM(
    "ops_employee",
    "ops_manager",
    "maintenance_service",
    "regional_manager",
    "admin",
    name="userrole",
    create_type=False,
)


def upgrade() -> None:
    op.create_table(
        "invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("role", _userrole, nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_by", sa.Integer(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="invitations_created_by_fk",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["used_by"],
            ["users.id"],
            name="invitations_used_by_fk",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("token_hash", name="invitations_token_hash_key"),
        sa.CheckConstraint(
            "token_hash ~ '^[0-9a-f]{64}$'", name="invitations_token_hash_format"
        ),
        sa.CheckConstraint("expires_at > created_at", name="invitations_expiry"),
        sa.CheckConstraint(
            "(used_at IS NULL) = (used_by IS NULL)", name="invitations_used_pair"
        ),
        sa.CheckConstraint(
            "used_at IS NULL OR revoked_at IS NULL", name="invitations_used_or_revoked"
        ),
        sa.CheckConstraint("used_at >= created_at", name="invitations_used_time"),
        sa.CheckConstraint("revoked_at >= created_at", name="invitations_revoked_time"),
    )
    op.create_index("idx_invitations_expires_at", "invitations", ["expires_at"])

    op.create_table(
        "invitation_ops",
        sa.Column("invitation_id", sa.Uuid(), nullable=False),
        sa.Column("ops_index", sa.String(6), nullable=False),
        sa.PrimaryKeyConstraint("invitation_id", "ops_index"),
        sa.ForeignKeyConstraint(
            ["invitation_id"],
            ["invitations.id"],
            name="invitation_ops_invitation_fk",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ops_index"],
            ["ops_passports.ops_index"],
            name="invitation_ops_passport_fk",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("idx_invitation_ops_ops_index", "invitation_ops", ["ops_index"])

    op.create_table(
        "invitation_regions",
        sa.Column("invitation_id", sa.Uuid(), nullable=False),
        sa.Column("region_id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("invitation_id", "region_id"),
        sa.ForeignKeyConstraint(
            ["invitation_id"],
            ["invitations.id"],
            name="invitation_regions_invitation_fk",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["region_id"],
            ["regions.id"],
            name="invitation_regions_region_fk",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "idx_invitation_regions_region_id", "invitation_regions", ["region_id"]
    )

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="user_sessions_user_fk",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("token_hash", name="user_sessions_token_hash_key"),
        sa.CheckConstraint(
            "token_hash ~ '^[0-9a-f]{64}$'", name="user_sessions_token_hash_format"
        ),
        sa.CheckConstraint("expires_at > created_at", name="user_sessions_expiry"),
        sa.CheckConstraint(
            "revoked_at >= created_at", name="user_sessions_revoked_time"
        ),
    )
    op.create_index("idx_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_index("idx_user_sessions_expires_at", "user_sessions", ["expires_at"])


def downgrade() -> None:
    op.drop_table("user_sessions")
    op.drop_table("invitation_regions")
    op.drop_table("invitation_ops")
    op.drop_table("invitations")
