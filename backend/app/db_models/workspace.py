"""Таблицы каталога и квитанций текущего API."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    JSON,
    Numeric,
    UniqueConstraint,
    text,
)
from sqlmodel import Field, SQLModel


class WorkspaceBranch(SQLModel, table=True):
    __tablename__ = "workspace_branches"
    __table_args__ = (
        UniqueConstraint("ops_index", name="workspace_branch_ops_index_key"),
        ForeignKeyConstraint(
            ["ops_index"],
            ["ops_passports.ops_index"],
            name="workspace_branch_passport_fk",
        ),
        CheckConstraint(
            "ops_index = postal_index", name="workspace_branch_matching_index"
        ),
        CheckConstraint(
            "postal_index ~ '^[0-9]{6}$'", name="workspace_branch_postal_index"
        ),
        CheckConstraint(
            "origin IN ('legacy', 'analyst', 'user')", name="workspace_branch_origin"
        ),
        CheckConstraint(
            "origin = 'legacy' OR ops_index IS NOT NULL",
            name="workspace_branch_passport_required",
        ),
        CheckConstraint("area > 0", name="workspace_branch_area"),
    )

    id: str = Field(primary_key=True, max_length=128)
    ops_index: str | None = Field(default=None, max_length=6)
    origin: str = Field(
        default="user", max_length=7, sa_column_kwargs={"server_default": "user"}
    )
    postal_index: str = Field(max_length=6)
    city: str
    address: str
    area: Decimal = Field(sa_type=Numeric)
    hours: str
    format: str
    assigned: bool
    region: str | None = None


class WorkspaceRevision(SQLModel, table=True):
    __tablename__ = "workspace_revision"
    __table_args__ = (CheckConstraint("id = 1", name="workspace_single_revision"),)

    id: int = Field(primary_key=True, sa_column_kwargs={"autoincrement": False})
    revision: UUID | None = Field(
        default=None,
        nullable=False,
        sa_column_kwargs={"server_default": text("gen_random_uuid()")},
    )


class WorkspaceReceipt(SQLModel, table=True):
    __tablename__ = "workspace_receipts"
    __table_args__ = (
        UniqueConstraint(
            "branch_id", "period", "resource", name="workspace_receipt_key"
        ),
        CheckConstraint(
            "period ~ '^(19|20)[0-9]{2}-(0[1-9]|1[0-2])$'",
            name="workspace_receipt_period",
        ),
        CheckConstraint(
            "resource IN ('electricity', 'water', 'heat', 'gas')",
            name="workspace_receipt_resource",
        ),
        CheckConstraint(
            "quantity BETWEEN 0 AND 1000000000000", name="workspace_receipt_quantity"
        ),
        CheckConstraint(
            "tariff BETWEEN 0 AND 1000000000000000", name="workspace_receipt_tariff"
        ),
        CheckConstraint(
            "amount BETWEEN 0 AND 1000000000000", name="workspace_receipt_amount"
        ),
        CheckConstraint(
            "workspace_receipt_source_is_valid(source)", name="workspace_receipt_source"
        ),
    )

    id: int | None = Field(default=None, primary_key=True, sa_type=BigInteger)
    branch_id: str = Field(foreign_key="workspace_branches.id", max_length=128)
    period: str = Field(max_length=7)
    resource: str = Field(max_length=11)
    quantity: Decimal = Field(sa_type=Numeric)
    tariff: Decimal | None = Field(default=None, sa_type=Numeric)
    amount: Decimal | None = Field(default=None, sa_type=Numeric)
    # Исходные строки могут содержать экранированные символы, которые JSONB отклоняет.
    source: dict = Field(sa_column=Column(JSON, nullable=False))
