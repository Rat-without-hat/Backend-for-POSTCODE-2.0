from typing import Annotated

from fastapi import Depends, Request

from .repository import WorkspaceRepository


def get_repository(request: Request) -> WorkspaceRepository:
    """Get the workspace repository shared by the application's routes."""
    return request.app.state.repository


Repository = Annotated[WorkspaceRepository, Depends(get_repository)]
