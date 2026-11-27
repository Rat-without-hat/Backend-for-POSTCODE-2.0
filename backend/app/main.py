from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .branch_router import router as branch_router
from .dependencies import Repository
from .models import (
    ApiError,
    ErrorDetail,
    ReceiptBatch,
    ReceiptSnapshot,
    ValidationIssue,
)
from .repository import (
    InMemoryWorkspaceRepository,
    RevisionConflict,
    UnknownBranch,
    WorkspaceRepository,
    load_demo_branches,
)


def create_app(repository: WorkspaceRepository | None = None) -> FastAPI:
    app = FastAPI(title="ЭнергоДозор API", version="0.1.0")
    app.state.repository = repository if repository is not None else InMemoryWorkspaceRepository(load_demo_branches())
    app.include_router(branch_router)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        issues = tuple(
            ValidationIssue(path=issue["loc"], type=issue["type"], message=issue["msg"])
            for issue in exc.errors()[:25]
        )
        error = ApiError(detail=ErrorDetail(
            code="invalid_payload",
            message="Проверьте данные запроса и попробуйте снова.",
            issues=issues,
        ))
        return JSONResponse(status_code=422, content=error.model_dump(mode="json"))

    @app.get("/api/health", tags=["service"])
    def health() -> dict[str, Literal["ok"]]:
        return {"status": "ok"}

    @app.get("/api/receipts", response_model_exclude_none=True, tags=["receipts"])
    def receipts(repo: Repository) -> ReceiptSnapshot:
        return repo.receipt_snapshot()

    @app.post(
        "/api/receipts/batch",
        response_model_exclude_none=True,
        responses={409: {"model": ApiError}, 422: {"model": ApiError}},
        tags=["receipts"],
    )
    def save_batch(batch: ReceiptBatch, repo: Repository) -> ReceiptSnapshot:
        try:
            return repo.save_receipts(batch.receipts, batch.expectedRevision)
        except RevisionConflict as error:
            detail = ErrorDetail(
                code="revision_conflict",
                message="Данные изменились. Обновите записи и проверьте их перед сохранением.",
            )
            raise HTTPException(status_code=409, detail=detail.model_dump(mode="json")) from error
        except UnknownBranch as error:
            detail = ErrorDetail(code="unknown_branch", message="В пакете есть неизвестное отделение.")
            raise HTTPException(status_code=422, detail=detail.model_dump(mode="json")) from error

    return app
