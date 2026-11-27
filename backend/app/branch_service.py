from uuid import uuid4

from .models import Branch, BranchCreate
from .repository import BranchIdConflict, WorkspaceRepository


class BranchService:
    """Apply branch creation rules before saving to the workspace."""

    def __init__(self, repository: WorkspaceRepository) -> None:
        self._repository = repository

    def create_branch(self, data: BranchCreate) -> Branch:
        """Create an unassigned branch, letting a duplicate location fail."""
        fields = data.model_dump()
        while True:
            branch = Branch(id=str(uuid4()), assigned=False, **fields)
            try:
                return self._repository.create_branch(branch)
            except BranchIdConflict:
                continue
