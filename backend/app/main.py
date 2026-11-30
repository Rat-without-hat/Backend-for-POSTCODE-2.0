from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .config import Settings
from .database import create_database_engine
from .postgres_repository import PostgresWorkspaceRepository
from .schemas import (
    ApiError,
    Branch,
    DatasetHistory,
    ErrorDetail,
    ReceiptBatch,
    ReceiptSnapshot,
    ValidationIssue,
)
from .repository import (
    InactiveBranch,
    InMemoryWorkspaceRepository,
    RevisionConflict,
    UnknownBranch,
    WorkspaceRepository,
    load_demo_branches,
)


async def get_repository(request: Request) -> WorkspaceRepository:
    return request.app.state.repository


Repository = Annotated[WorkspaceRepository, Depends(get_repository)]


def create_app(
    repository: WorkspaceRepository | None = None, *, settings: Settings | None = None
) -> FastAPI:
    engine = None
    if repository is None:
        settings = settings if settings is not None else Settings()
        url = settings.postgres_url()
        if url is None:
            repository = InMemoryWorkspaceRepository(load_demo_branches())
        else:
            engine = create_database_engine(url, echo=settings.database_echo)
            repository = PostgresWorkspaceRepository(engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            if engine is not None:
                await engine.dispose()

    app = FastAPI(title="ЭнергоДозор API", version="0.1.0", lifespan=lifespan)
    app.state.repository = repository

    @app.exception_handler(RequestValidationError)
    async def validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        issues = tuple(
            ValidationIssue(path=issue["loc"], type=issue["type"], message=issue["msg"])
            for issue in exc.errors()[:25]
        )
        error = ApiError(
            detail=ErrorDetail(
                code="invalid_payload",
                message="Проверьте поля квитанций и попробуйте снова.",
                issues=issues,
            )
        )
        return JSONResponse(status_code=422, content=error.model_dump(mode="json"))

    @app.get("/api/health", tags=["service"])
    async def health() -> dict[str, Literal["ok"]]:
        return {"status": "ok"}

    @app.get("/api/branches", response_model_exclude_none=True, tags=["branches"])
    async def branches(repo: Repository) -> tuple[Branch, ...]:
        return await repo.list_branches()

    @app.get("/api/history", tags=["readings"])
    async def history(repo: Repository) -> DatasetHistory:
        return await repo.dataset_history()

    @app.get("/api/receipts", response_model_exclude_none=True, tags=["receipts"])
    async def receipts(repo: Repository) -> ReceiptSnapshot:
        return await repo.receipt_snapshot()

    @app.post(
        "/api/receipts/batch",
        response_model_exclude_none=True,
        responses={409: {"model": ApiError}, 422: {"model": ApiError}},
        tags=["receipts"],
    )
    async def save_batch(batch: ReceiptBatch, repo: Repository) -> ReceiptSnapshot:
        try:
            return await repo.save_receipts(batch.receipts, batch.expectedRevision)
        except RevisionConflict as error:
            detail = ErrorDetail(
                code="revision_conflict",
                message="Данные изменились. Обновите записи и проверьте их перед сохранением.",
            )
            raise HTTPException(
                status_code=409, detail=detail.model_dump(mode="json")
            ) from error
        except UnknownBranch as error:
            detail = ErrorDetail(
                code="unknown_branch", message="В пакете есть неизвестное отделение."
            )
            raise HTTPException(
                status_code=422, detail=detail.model_dump(mode="json")
            ) from error
        except InactiveBranch as error:
            detail = ErrorDetail(
                code="inactive_branch",
                message="В пакете есть архивное ОПС или ОПС, исключённое из снимка.",
            )
            raise HTTPException(
                status_code=422, detail=detail.model_dump(mode="json")
            ) from error

    return app
