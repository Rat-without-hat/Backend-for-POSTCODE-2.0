from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import and_, column, func, or_, select, table, text, true, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from .db_models import (
    OpsPassport,
    Region,
    User,
    UserOps,
    UserRegion,
    UserRole,
    WorkspaceBranch,
    WorkspaceReceipt,
    WorkspaceRevision,
)
from .repository import InactiveBranch, RevisionConflict, UnknownBranch
from .schemas import (
    Branch,
    DatasetHistory,
    DatasetRecommendation,
    HistoricalReceipt,
    Receipt,
    ReceiptSnapshot,
)

branches = WorkspaceBranch.__table__
passports = OpsPassport.__table__
regions = Region.__table__
users = User.__table__
user_ops = UserOps.__table__
user_regions = UserRegion.__table__
receipts = WorkspaceReceipt.__table__
state = WorkspaceRevision.__table__

catalog = table("ops_list", column("ops_index"), schema="analyst_2026")
_in_analyst_snapshot = select(catalog.c.ops_index).where(
    catalog.c.ops_index == branches.c.ops_index
).exists()

# Keep old and retired branches addressable when they have receipts.
_visible_branch = or_(
    branches.c.origin == "user",
    _in_analyst_snapshot,
    ~select(catalog.c.ops_index).exists(),
    select(receipts.c.id).where(receipts.c.branch_id == branches.c.id).exists(),
)

# A shared lock serializes receipt writes with updates to the passport's archive status.
_passport_archived = (
    select(passports.c.is_archived)
    .where(passports.c.ops_index == branches.c.ops_index)
    .with_for_update(read=True)
    .scalar_subquery()
)
_accepts_receipts = and_(
    or_(branches.c.origin != "analyst", _in_analyst_snapshot),
    _passport_archived.is_not(True),
)

_history_query = text("""
    SELECT b.id AS "branchId", h.period, h.resource, h.quantity, h.amount, h.flagged
    FROM analyst_2026.monthly_readings h
    JOIN workspace_branches b ON b.ops_index = h.branch_id
    ORDER BY b.id, h.period, h.resource
""")
_recommendations_query = text("""
    SELECT r.rec_id AS id, b.id AS "branchId", r.category, r.problem_reason AS reason,
           r.recommended_action AS action, r.annual_saving_rub AS "annualSaving",
           r.implementation_cost_rub AS "implementationCost", r.payback_months AS "paybackMonths"
    FROM analyst_2026.ai_recommendations r
    JOIN workspace_branches b ON b.ops_index = r.ops_index
    ORDER BY r.rec_id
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

    async def list_branches(self, *, user_id: int | None = None) -> tuple[Branch, ...]:
        """List the catalog and mark branches assigned to a trusted user ID, if given."""
        if user_id is None:
            assigned = and_(branches.c.origin == "legacy", branches.c.assigned)
        else:
            assigned = select(user_ops.c.user_id).select_from(user_ops.join(users)).where(
                user_ops.c.user_id == user_id,
                user_ops.c.ops_index == branches.c.ops_index,
                users.c.is_active,
            ).exists()

        query = select(
            branches.c.id,
            branches.c.postal_index.label("index"),
            func.coalesce(passports.c.settlement, branches.c.city).label("city"),
            func.coalesce(passports.c.address, branches.c.address).label("address"),
            func.coalesce(passports.c.total_area_m2, branches.c.area).label("area"),
            func.coalesce(
                passports.c.work_schedule["text"].astext, branches.c.hours
            ).label("hours"),
            branches.c.format,
            assigned.label("assigned"),
            func.coalesce(regions.c.name, branches.c.region).label("region"),
        ).select_from(
            branches.outerjoin(passports, branches.c.ops_index == passports.c.ops_index)
            .outerjoin(regions, passports.c.region_id == regions.c.id)
        ).where(_visible_branch).order_by(_in_analyst_snapshot.desc(), branches.c.id)
        async with self._engine.connect() as connection:
            rows = (await connection.execute(query)).mappings()
            return tuple(Branch.model_validate(row) for row in rows)

    async def can_create_branch(self, user_id: int, region_id: int) -> bool:
        """Check an authenticated regional manager's right to create a branch."""
        permission = select(user_regions.c.user_id).select_from(
            user_regions.join(users)
        ).where(
            user_regions.c.user_id == user_id,
            user_regions.c.region_id == region_id,
            users.c.is_active,
            users.c.role == UserRole.REGIONAL_MANAGER,
        )
        async with self._engine.connect() as connection:
            return bool(await connection.scalar(select(permission.exists())))

    async def can_edit_branch(self, user_id: int, branch_id: str) -> bool:
        """Check the authenticated user's assignment to the exact workspace branch."""
        permission = select(user_ops.c.user_id).select_from(
            user_ops.join(users)
            .join(branches, user_ops.c.ops_index == branches.c.ops_index)
            .join(passports, branches.c.ops_index == passports.c.ops_index)
        ).where(
            user_ops.c.user_id == user_id,
            branches.c.id == branch_id,
            users.c.is_active,
            users.c.role.in_(
                (UserRole.REGIONAL_MANAGER, UserRole.OPS_MANAGER, UserRole.ADMIN)
            ),
            ~passports.c.is_archived,
        )
        async with self._engine.connect() as connection:
            return bool(await connection.scalar(select(permission.exists())))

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

            branch_ids = {receipt.branchId for receipt in batch}
            # PostgreSQL text cannot represent NUL.
            if any("\x00" in branch_id for branch_id in branch_ids):
                raise UnknownBranch
            eligibility = select(branches.c.id, _accepts_receipts).where(
                branches.c.id.in_(branch_ids),
                or_(branches.c.origin != "legacy", _visible_branch),
            ).with_for_update(read=True, of=branches)
            can_write = dict((await connection.execute(eligibility)).tuples().all())
            if branch_ids - can_write.keys():
                raise UnknownBranch
            if not all(can_write.values()):
                raise InactiveBranch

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
