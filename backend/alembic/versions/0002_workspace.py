"""Каталог и квитанции, обслуживаемые API."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    branches = op.create_table(
        "workspace_branches",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("postal_index", sa.String(6), nullable=False),
        sa.Column("city", sa.String(), nullable=False),
        sa.Column("address", sa.String(), nullable=False),
        sa.Column("area", sa.Integer(), nullable=False),
        sa.Column("hours", sa.String(), nullable=False),
        sa.Column("format", sa.String(), nullable=False),
        sa.Column("assigned", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "postal_index ~ '^[0-9]{6}$'", name="workspace_branch_postal_index"
        ),
        sa.CheckConstraint("area > 0", name="workspace_branch_area"),
    )
    state = op.create_table(
        "workspace_revision",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column(
            "revision",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.CheckConstraint("id = 1", name="workspace_single_revision"),
    )
    op.create_table(
        "workspace_receipts",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "branch_id",
            sa.String(128),
            sa.ForeignKey("workspace_branches.id"),
            nullable=False,
        ),
        sa.Column("period", sa.String(7), nullable=False),
        sa.Column("resource", sa.String(11), nullable=False),
        sa.Column("quantity", sa.Numeric(), nullable=False),
        sa.Column("tariff", sa.Numeric()),
        sa.Column("amount", sa.Numeric()),
        sa.Column("source", sa.JSON(), nullable=False),
        sa.UniqueConstraint(
            "branch_id", "period", "resource", name="workspace_receipt_key"
        ),
        sa.CheckConstraint(
            "period ~ '^(19|20)[0-9]{2}-(0[1-9]|1[0-2])$'",
            name="workspace_receipt_period",
        ),
        sa.CheckConstraint(
            "resource IN ('electricity', 'water', 'heat', 'gas')",
            name="workspace_receipt_resource",
        ),
        sa.CheckConstraint(
            "quantity BETWEEN 0 AND 1000000000000", name="workspace_receipt_quantity"
        ),
        sa.CheckConstraint(
            "tariff BETWEEN 0 AND 1000000000000000", name="workspace_receipt_tariff"
        ),
        sa.CheckConstraint(
            "amount BETWEEN 0 AND 1000000000000", name="workspace_receipt_amount"
        ),
    )
    # Снимок shared/branches.json на момент создания ревизии.
    columns = (
        "id",
        "postal_index",
        "city",
        "address",
        "area",
        "hours",
        "format",
        "assigned",
    )
    demo = (
        (
            "DEMO-MSK-01",
            "101000",
            "Москва",
            "ул. Мясницкая, 26",
            184,
            "08:00–20:00",
            "Городское",
            True,
        ),
        (
            "DEMO-MSK-02",
            "125009",
            "Москва",
            "ул. Тверская, 7",
            146,
            "09:00–20:00",
            "Городское",
            True,
        ),
        (
            "DEMO-MSK-03",
            "119019",
            "Москва",
            "ул. Арбат, 24",
            127,
            "09:00–19:00",
            "Городское",
            False,
        ),
        (
            "DEMO-MSK-04",
            "115184",
            "Москва",
            "Пятницкая ул., 37",
            196,
            "08:00–20:00",
            "Городское",
            False,
        ),
        (
            "DEMO-MSK-05",
            "121069",
            "Москва",
            "Поварская ул., 10",
            105,
            "09:00–19:00",
            "Городское",
            False,
        ),
        (
            "DEMO-MSK-06",
            "129090",
            "Москва",
            "проспект Мира, 15",
            169,
            "08:00–20:00",
            "Городское",
            False,
        ),
    )
    op.bulk_insert(branches, [dict(zip(columns, row, strict=True)) for row in demo])
    op.bulk_insert(state, [{"id": 1}])


def downgrade() -> None:
    op.drop_table("workspace_receipts")
    op.drop_table("workspace_revision")
    op.drop_table("workspace_branches")
