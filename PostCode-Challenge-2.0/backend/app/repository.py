from pathlib import Path
from threading import Lock
from typing import Protocol
from uuid import UUID, uuid4

from pydantic import TypeAdapter

from .models import Branch, Receipt, ReceiptKey, ReceiptSnapshot


class RevisionConflict(Exception):
    """The workspace has changed since the caller read the snapshot."""


class UnknownBranch(Exception):
    """The batch refers to an unknown branch."""


class WorkspaceRepository(Protocol):
    def list_branches(self) -> tuple[Branch, ...]: ...

    def receipt_snapshot(self) -> ReceiptSnapshot:
        """Read the revision and rows from the same consistent state."""
        ...

    def save_receipts(self, receipts: tuple[Receipt, ...], expected_revision: UUID) -> ReceiptSnapshot:
        """Check revision and branch IDs, then upsert the entire batch or change nothing."""
        ...


class InMemoryWorkspaceRepository:
    def __init__(self, branches: tuple[Branch, ...]) -> None:
        self._branches = branches
        self._branch_ids = frozenset(branch.id for branch in branches)
        self._lock = Lock()
        self._receipts: dict[ReceiptKey, Receipt] = {}
        self._revision = uuid4()

    def list_branches(self) -> tuple[Branch, ...]:
        return self._branches

    def _snapshot(self) -> ReceiptSnapshot:
        return ReceiptSnapshot(revision=self._revision, receipts=tuple(self._receipts.values()))

    def receipt_snapshot(self) -> ReceiptSnapshot:
        with self._lock:
            return self._snapshot()

    def save_receipts(self, receipts: tuple[Receipt, ...], expected_revision: UUID) -> ReceiptSnapshot:
        with self._lock:
            if expected_revision != self._revision:
                raise RevisionConflict
            if any(receipt.branchId not in self._branch_ids for receipt in receipts):
                raise UnknownBranch
            changed = {
                receipt.key: receipt for receipt in receipts
                if self._receipts.get(receipt.key) != receipt
            }
            if changed:
                self._receipts.update(changed)
                self._revision = uuid4()
            return self._snapshot()


def load_demo_branches() -> tuple[Branch, ...]:
    path = Path(__file__).resolve().parents[2] / "shared" / "branches.json"
    return TypeAdapter(tuple[Branch, ...]).validate_json(path.read_bytes())
