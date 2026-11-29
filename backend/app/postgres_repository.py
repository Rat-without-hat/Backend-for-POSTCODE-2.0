from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import column, or_, select, table, text, true, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from .db_models.workspace import WorkspaceBranch, WorkspaceReceipt, WorkspaceRevision
from .repository import RevisionConflict, UnknownBranch
from .schemas import (
    Branch,
    DatasetHistory,
    DatasetRecommendation,
    HistoricalReceipt,
    Receipt,
    ReceiptSnapshot,
)

branches = WorkspaceBranch.__table__
receipts = WorkspaceReceipt.__table__
state = WorkspaceRevision.__table__

catalog = table("ops_list", column("ops_index"), schema="analyst_2026")
_active_branch = select(catalog.c.ops_index).where(catalog.c.ops_index == branches.c.id).exists()

# Keep legacy branches with user receipts addressable after loading the archive.
_visible_branch = or_(
    _active_branch,
    ~select(catalog.c.ops_index).exists(),
    select(receipts.c.id).where(receipts.c.branch_id == branches.c.id).exists(),
)

_history_query = text("""
    SELECT branch_id AS "branchId", period, resource, quantity, amount, flagged
    FROM analyst_2026.monthly_readings
    ORDER BY branch_id, period, resource
""")
_recommendations_query = text("""
    SELECT rec_id AS id, ops_index AS "branchId", category, problem_reason AS reason,
           recommended_action AS action, annual_saving_rub AS "annualSaving",
           implementation_cost_rub AS "implementationCost", payback_months AS "paybackMonths"
    FROM analyst_2026.ai_recommendations
    ORDER BY rec_id
""")

_snapshot_query = (
    select(state.c.revision, *receipts.c)
    .select_from(state.outerjoin(receipts, true()))
    .where(state.c.id == 1)
    .order_by(receipts.c.id)
)
_upsert = insert(receipts)
_upsert = _upsert.on_conflict_do_update(
    constraint="workspace_receipt_key",
    set_={
        "quantity": _upsert.excluded.quantity,
        "tariff": _upsert.excluded.tariff,
        "amount": _upsert.excluded.amount,
        "source": _upsert.excluded.source,
    },
)


def _receipt_parameters(receipt: Receipt) -> dict:
    return {
        "branch_id": receipt.branchId,
        "period": receipt.period,
        "resource": receipt.resource,
        "quantity": Decimal(str(receipt.quantity)),
        "tariff": Decimal(str(receipt.tariff)) if receipt.tariff is not None else None,
        "amount": Decimal(str(receipt.amount)) if receipt.amount is not None else None,
        "source": receipt.source.model_dump(mode="json", exclude_none=True),
    }


async def _read_snapshot(connection: AsyncConnection) -> ReceiptSnapshot:
    # Один SQL-запрос видит и ревизию, и записи в одном снимке READ COMMITTED.
    rows = (await connection.execute(_snapshot_query)).mappings().all()
    if not rows:
        raise RuntimeError("Не найдена строка ревизии. Проверьте миграции PostgreSQL.")
    return ReceiptSnapshot(
        revision=rows[0]["revision"],
        receipts=tuple(
            Receipt(
                branchId=row["branch_id"],
                period=row["period"],
                resource=row["resource"],
                quantity=row["quantity"],
                tariff=row["tariff"],
                amount=row["amount"],
                source=row["source"],
            )
            for row in rows
            if row["id"] is not None
        ),
    )


class PostgresWorkspaceRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def list_branches(self) -> tuple[Branch, ...]:
        query = select(
            branches.c.id,
            branches.c.postal_index.label("index"),
            branches.c.city,
            branches.c.address,
            branches.c.area,
            branches.c.hours,
            branches.c.format,
            branches.c.assigned,
            branches.c.region,
        ).where(_visible_branch).order_by(_active_branch.desc(), branches.c.id)
        async with self._engine.connect() as connection:
            rows = (await connection.execute(query)).mappings()
            return tuple(Branch.model_validate(row) for row in rows)

    async def dataset_history(self) -> DatasetHistory:
        async with self._engine.connect() as connection:
            await connection.execution_options(isolation_level="REPEATABLE READ")
            readings = (await connection.execute(_history_query)).mappings()
            recommendations = (await connection.execute(_recommendations_query)).mappings()
            return DatasetHistory(
                receipts=tuple(HistoricalReceipt.model_validate(row) for row in readings),
                recommendations=tuple(DatasetRecommendation.model_validate(row) for row in recommendations),
            )

    async def receipt_snapshot(self) -> ReceiptSnapshot:
        async with self._engine.connect() as connection:
            return await _read_snapshot(connection)

    async def save_receipts(
        self, batch: tuple[Receipt, ...], expected_revision: UUID
    ) -> ReceiptSnapshot:
        async with self._engine.begin() as connection:
            current_revision = await connection.scalar(
                select(state.c.revision).where(state.c.id == 1).with_for_update()
            )
            if current_revision is None:
                raise RuntimeError(
                    "Не найдена строка ревизии. Проверьте миграции PostgreSQL."
                )
            if current_revision != expected_revision:
                raise RevisionConflict

            branch_ids = set((await connection.scalars(
                select(branches.c.id).where(_visible_branch)
            )).all())
            if any(receipt.branchId not in branch_ids for receipt in batch):
                raise UnknownBranch

            snapshot = await _read_snapshot(connection)
            current = {receipt.key: receipt for receipt in snapshot.receipts}
            changed = {
                receipt.key: receipt
                for receipt in batch
                if current.get(receipt.key) != receipt
            }
            if not changed:
                return snapshot

            await connection.execute(
                _upsert, [_receipt_parameters(row) for row in changed.values()]
            )
            revision = uuid4()
            await connection.execute(
                update(state).where(state.c.id == 1).values(revision=revision)
            )
            current.update(changed)
            return ReceiptSnapshot(revision=revision, receipts=tuple(current.values()))
