"""Admin & Manager governance routes (audit logs)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_workspace_role
from app.db.session import get_db
from app.schemas.workspace import AuditEventResponse
from app.services.audit_service import list_workspace_audit_events

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/audit-logs", response_model=list[AuditEventResponse])
def get_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager")),
    db: Session = Depends(get_db),
) -> list[AuditEventResponse]:
    """Return workspace-scoped security and operational audit events."""
    events = list_workspace_audit_events(db, workspace_id=ctx.workspace_id, limit=limit)
    return [AuditEventResponse.model_validate(ev) for ev in events]
