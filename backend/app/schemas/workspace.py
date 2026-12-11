"""Pydantic schemas for workspaces, memberships, and audit logs."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9-]+$")


class WorkspaceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    created_at: datetime


class MembershipAddRequest(BaseModel):
    email: EmailStr
    role_name: str = Field(pattern=r"^(Admin|Manager|Member)$")


class MembershipResponse(BaseModel):
    id: UUID
    user_id: UUID
    user_email: EmailStr
    workspace_id: UUID
    role_name: str


class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID | None
    actor_user_id: UUID | None
    event_type: str
    resource_type: str
    resource_id: str
    metadata_json: dict[str, object]
    created_at: datetime
