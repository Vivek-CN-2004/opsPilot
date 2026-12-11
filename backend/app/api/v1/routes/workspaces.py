"""Workspace and membership management routes."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, get_current_user, require_workspace_role
from app.db.session import get_db
from app.models.user import User
from app.schemas.workspace import (
    MembershipAddRequest,
    MembershipResponse,
    WorkspaceCreateRequest,
    WorkspaceResponse,
)
from app.services.workspace_service import (
    add_workspace_member,
    create_workspace,
    list_user_workspaces,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("", response_model=list[WorkspaceResponse])
def get_my_workspaces(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WorkspaceResponse]:
    """List workspaces the current user belongs to."""
    return [WorkspaceResponse.model_validate(ws) for ws in list_user_workspaces(db, current_user.id)]


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
def create_new_workspace(
    payload: WorkspaceCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceResponse:
    """Create a new workspace with the creator assigned as Admin."""
    ws = create_workspace(db, payload, creator_user_id=current_user.id)
    return WorkspaceResponse.model_validate(ws)


@router.post("/{workspace_id}/members", response_model=MembershipResponse)
def add_member(
    workspace_id: uuid.UUID,
    payload: MembershipAddRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager")),
    db: Session = Depends(get_db),
) -> MembershipResponse:
    """Add or update a member's RBAC role within the active workspace."""
    if ctx.workspace_id != workspace_id:
        from app.core.exceptions import OpsPilotError

        raise OpsPilotError(
            message="Path workspace_id must match X-Workspace-ID header.",
            code="workspace_mismatch",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return add_workspace_member(
        db,
        workspace_id=workspace_id,
        payload=payload,
        actor_user_id=ctx.user.id,
    )
