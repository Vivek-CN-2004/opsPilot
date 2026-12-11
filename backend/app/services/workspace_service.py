"""Workspace creation, membership, and RBAC authorization service."""

import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import OpsPilotError
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMembership
from app.schemas.workspace import (
    MembershipAddRequest,
    MembershipResponse,
    WorkspaceCreateRequest,
)
from app.services.audit_service import record_audit_event
from app.services.auth_service import ensure_default_roles


def list_user_workspaces(db: Session, user_id: uuid.UUID) -> list[Workspace]:
    """Return workspaces where the user holds an active membership."""
    stmt = (
        select(Workspace)
        .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
        .where(WorkspaceMembership.user_id == user_id)
        .order_by(Workspace.created_at.asc())
    )
    return list(db.scalars(stmt).all())


def create_workspace(
    db: Session, payload: WorkspaceCreateRequest, creator_user_id: uuid.UUID
) -> Workspace:
    """Create a new workspace and assign the creator as Admin."""
    if db.scalar(select(Workspace.id).where(Workspace.slug == payload.slug)):
        raise OpsPilotError(
            message="Workspace slug already exists.",
            code="workspace_slug_exists",
            status_code=status.HTTP_409_CONFLICT,
        )

    roles = ensure_default_roles(db)
    workspace = Workspace(name=payload.name.strip(), slug=payload.slug)
    db.add(workspace)
    db.flush()

    membership = WorkspaceMembership(
        user_id=creator_user_id,
        workspace_id=workspace.id,
        role_id=roles["Admin"].id,
    )
    db.add(membership)
    record_audit_event(
        db,
        event_type="workspace_created",
        resource_type="workspace",
        resource_id=str(workspace.id),
        actor_user_id=creator_user_id,
        workspace_id=workspace.id,
        metadata={"slug": workspace.slug},
    )
    db.commit()
    db.refresh(workspace)
    return workspace


def add_workspace_member(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    payload: MembershipAddRequest,
    actor_user_id: uuid.UUID,
) -> MembershipResponse:
    """Add or update a user's role in a workspace."""
    target_user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if not target_user:
        raise OpsPilotError(
            message="Target user not found.",
            code="user_not_found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    roles = ensure_default_roles(db)
    role = roles[payload.role_name]
    existing = db.scalar(
        select(WorkspaceMembership).where(
            WorkspaceMembership.workspace_id == workspace_id,
            WorkspaceMembership.user_id == target_user.id,
        )
    )
    if existing:
        existing.role_id = role.id
        membership = existing
    else:
        membership = WorkspaceMembership(
            user_id=target_user.id,
            workspace_id=workspace_id,
            role_id=role.id,
        )
        db.add(membership)

    db.flush()
    record_audit_event(
        db,
        event_type="member_role_assigned",
        resource_type="workspace_membership",
        resource_id=str(membership.id),
        actor_user_id=actor_user_id,
        workspace_id=workspace_id,
        metadata={"target_user_id": str(target_user.id), "role": role.name},
    )
    db.commit()
    db.refresh(membership)
    return MembershipResponse(
        id=membership.id,
        user_id=target_user.id,
        user_email=target_user.email,
        workspace_id=workspace_id,
        role_name=role.name,
    )
