from fastapi import APIRouter, HTTPException, status

from .branch_service import BranchService
from .dependencies import Repository
from .models import ApiError, Branch, BranchCreate, ErrorDetail
from .repository import DuplicateBranch

router = APIRouter(prefix="/api/branches", tags=["branches"])


@router.get("")
def branches(repo: Repository) -> tuple[Branch, ...]:
    return repo.list_branches()


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ApiError}, 422: {"model": ApiError}},
)
def create_branch(data: BranchCreate, repo: Repository) -> Branch:
    try:
        return BranchService(repo).create_branch(data)
    except DuplicateBranch as error:
        detail = ErrorDetail(
            code="duplicate_branch",
            message=(
                "Отделение с таким индексом, регионом, городом "
                "и адресом уже существует."
            ),
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=detail.model_dump(mode="json"),
        ) from error
