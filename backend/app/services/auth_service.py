"""Authentication, user registration, and token lifecycle service."""

import re
import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import OpsPilotError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.models.workspace import Role, Workspace, WorkspaceMembership
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
    WorkspaceRoleSummary,
)
from app.services.audit_service import record_audit_event

DEFAULT_ROLES: dict[str, list[str]] = {
    "Admin": ["*"],
    "Manager": ["documents:*", "chat:*", "approvals:*", "evaluations:*", "audit:read"],
    "Member": ["documents:read", "documents:upload", "chat:*", "sql:read"],
}


def ensure_default_roles(db: Session) -> dict[str, Role]:
    """Ensure Admin, Manager, and Member roles exist and return them keyed by name."""
    existing = {role.name: role for role in db.scalars(select(Role)).all()}
    for name, perms in DEFAULT_ROLES.items():
        if name not in existing:
            role = Role(name=name, permissions=perms)
            db.add(role)
            db.flush()
            existing[name] = role
    return existing


def _build_unique_slug(db: Session, base_name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", base_name.lower()).strip("-") or "workspace"
    candidate = cleaned[:100]
    if not db.scalar(select(Workspace.id).where(Workspace.slug == candidate)):
        return candidate
    return f"{candidate[:90]}-{uuid.uuid4().hex[:8]}"


def register_user(db: Session, payload: RegisterRequest) -> UserResponse:
    """Register a new user, provision a default personal workspace, and audit."""
    normalized_email = payload.email.lower().strip()
    if db.scalar(select(User.id).where(User.email == normalized_email)):
        raise OpsPilotError(
            message="An account with this email already exists.",
            code="email_already_registered",
            status_code=status.HTTP_409_CONFLICT,
        )

    roles = ensure_default_roles(db)
    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()

    workspace = Workspace(
        name=f"{user.full_name}'s Workspace",
        slug=_build_unique_slug(db, user.full_name),
    )
    db.add(workspace)
    db.flush()

    membership = WorkspaceMembership(
        user_id=user.id,
        workspace_id=workspace.id,
        role_id=roles["Admin"].id,
    )
    db.add(membership)
    record_audit_event(
        db,
        event_type="user_registered",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        workspace_id=workspace.id,
        metadata={"email": user.email},
    )
    db.commit()
    db.refresh(user)
    return build_user_response(db, user)


def authenticate_user(db: Session, payload: LoginRequest) -> TokenResponse:
    """Validate user credentials and issue access + refresh JWT tokens."""
    normalized_email = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if not user or not verify_password(payload.password, user.password_hash):
        record_audit_event(
            db,
            event_type="login_failed",
            resource_type="user",
            resource_id=normalized_email,
            metadata={"reason": "invalid_credentials"},
        )
        db.commit()
        raise OpsPilotError(
            message="Invalid email or password.",
            code="invalid_credentials",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        raise OpsPilotError(
            message="User account is disabled.",
            code="inactive_user",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    record_audit_event(
        db,
        event_type="login_succeeded",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
    )
    db.commit()

    return TokenResponse(
        access_token=create_access_token(subject=str(user.id)),
        refresh_token=create_refresh_token(subject=str(user.id)),
    )


def refresh_tokens(db: Session, refresh_token: str) -> TokenResponse:
    """Validate a refresh token and issue a fresh token pair."""
    payload = decode_token(refresh_token, expected_type="refresh")
    user_id = uuid.UUID(payload["sub"])
    user = db.scalar(select(User).where(User.id == user_id, User.is_active.is_(True)))
    if not user:
        raise OpsPilotError(
            message="User not found or inactive.",
            code="invalid_token",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return TokenResponse(
        access_token=create_access_token(subject=str(user.id)),
        refresh_token=create_refresh_token(subject=str(user.id)),
    )


def build_user_response(db: Session, user: User) -> UserResponse:
    """Build UserResponse with all workspace memberships and roles."""
    stmt = (
        select(WorkspaceMembership, Workspace, Role)
        .join(Workspace, WorkspaceMembership.workspace_id == Workspace.id)
        .join(Role, WorkspaceMembership.role_id == Role.id)
        .where(WorkspaceMembership.user_id == user.id)
    )
    summaries = [
        WorkspaceRoleSummary(
            workspace_id=ws.id,
            workspace_name=ws.name,
            workspace_slug=ws.slug,
            role=role.name,
        )
        for _mem, ws, role in db.execute(stmt).all()
    ]
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        created_at=user.created_at,
        workspaces=summaries,
    )
