"""FastAPI dependencies for authentication, workspace isolation, and RBAC."""

import uuid
from dataclasses import dataclass

from fastapi import Depends, Header, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import OpsPilotError
from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import User
from app.models.workspace import Role, WorkspaceMembership

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class WorkspaceContext:
    """Verified user + workspace + role context for authorized endpoints."""

    user: User
    workspace_id: uuid.UUID
    role_name: str


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and validate the authenticated user from a Bearer JWT."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise OpsPilotError(
            message="Authentication credentials were not provided.",
            code="not_authenticated",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    payload = decode_token(credentials.credentials, expected_type="access")
    try:
        user_id = uuid.UUID(payload["sub"])
    except ValueError as exc:
        raise OpsPilotError(
            message="Invalid token subject.",
            code="invalid_token",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    user = db.scalar(select(User).where(User.id == user_id, User.is_active.is_(True)))
    if not user:
        raise OpsPilotError(
            message="User account not found or inactive.",
            code="invalid_token",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return user


def require_workspace_role(*allowed_roles: str):
    """Enforce workspace membership and RBAC role check in backend services."""

    def _dependency(
        x_workspace_id: str | None = Header(default=None, alias="X-Workspace-ID"),
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> WorkspaceContext:
        if not x_workspace_id:
            raise OpsPilotError(
                message="X-Workspace-ID header is required.",
                code="workspace_required",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        try:
            workspace_id = uuid.UUID(x_workspace_id)
        except ValueError as exc:
            raise OpsPilotError(
                message="Invalid X-Workspace-ID format.",
                code="invalid_workspace_id",
                status_code=status.HTTP_400_BAD_REQUEST,
            ) from exc

        row = db.execute(
            select(WorkspaceMembership, Role)
            .join(Role, WorkspaceMembership.role_id == Role.id)
            .where(
                WorkspaceMembership.user_id == current_user.id,
                WorkspaceMembership.workspace_id == workspace_id,
            )
        ).first()
        if not row:
            raise OpsPilotError(
                message="You do not have access to this workspace.",
                code="workspace_forbidden",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        _membership, role = row
        if allowed_roles and role.name not in allowed_roles:
            raise OpsPilotError(
                message=f"Role '{role.name}' is not permitted for this action.",
                code="insufficient_role",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        return WorkspaceContext(
            user=current_user,
            workspace_id=workspace_id,
            role_name=role.name,
        )

    return _dependency
