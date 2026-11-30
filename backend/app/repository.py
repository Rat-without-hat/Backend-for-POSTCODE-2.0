from pathlib import Path
from threading import Lock
from typing import Protocol
from uuid import UUID, uuid4

from pydantic import TypeAdapter

from .schemas import Branch, DatasetHistory, Receipt, ReceiptKey, ReceiptSnapshot


class RevisionConflict(Exception):
    """The workspace has changed since the caller read the snapshot."""


class UnknownBranch(Exception):
    """The batch refers to an unknown branch."""


class InactiveBranch(Exception):
    """The batch refers to a branch closed for receipt writes."""


class WorkspaceRepository(Protocol):
    async def list_branches(self) -> tuple[Branch, ...]: ...

    async def dataset_history(self) -> DatasetHistory: ...

    async def receipt_snapshot(self) -> ReceiptSnapshot:
        """Read the revision and rows from the same consistent state."""
        ...

    async def save_receipts(
        self, receipts: tuple[Receipt, ...], expected_revision: UUID
    ) -> ReceiptSnapshot:
        """Validate the revision and branch write eligibility before saving the entire batch."""
        ...


class InMemoryWorkspaceRepository:
    def __init__(self, branches: tuple[Branch, ...]) -> None:
        self._branches = branches
        self._branch_ids = frozenset(branch.id for branch in branches)
        self._lock = Lock()
        self._receipts: dict[ReceiptKey, Receipt] = {}
        self._revision = uuid4()

    async def list_branches(self) -> tuple[Branch, ...]:
        return self._branches

    async def dataset_history(self) -> DatasetHistory:
        return DatasetHistory()

    def _snapshot(self) -> ReceiptSnapshot:
        return ReceiptSnapshot(
            revision=self._revision, receipts=tuple(self._receipts.values())
        )

    async def receipt_snapshot(self) -> ReceiptSnapshot:
        with self._lock:
            return self._snapshot()

    async def save_receipts(
        self, receipts: tuple[Receipt, ...], expected_revision: UUID
    ) -> ReceiptSnapshot:
        with self._lock:
            if expected_revision != self._revision:
                raise RevisionConflict
            if any(receipt.branchId not in self._branch_ids for receipt in receipts):
                raise UnknownBranch
            changed = {
                receipt.key: receipt
                for receipt in receipts
                if self._receipts.get(receipt.key) != receipt
            }
            if changed:
                self._receipts.update(changed)
                self._revision = uuid4()
            return self._snapshot()


def load_demo_branches() -> tuple[Branch, ...]:
    path = Path(__file__).resolve().parents[2] / "shared" / "branches.json"
    return TypeAdapter(tuple[Branch, ...]).validate_json(path.read_bytes())
