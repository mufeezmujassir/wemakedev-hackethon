"""Validated public input contracts (no ORM entities accepted as input)."""
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, model_validator


class Login(BaseModel):
    email: EmailStr
    password: str


class TenantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=100)
    industry: str | None = None
    contact_email: EmailStr | None = None
    description: str | None = None
    configuration: dict[str, Any] = Field(default_factory=dict)


class TenantPatch(BaseModel):
    name: str | None = None
    status: Literal["ACTIVE", "SUSPENDED", "ARCHIVED"] | None = None
    description: str | None = None
    configuration: dict[str, Any] | None = None


class UserCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=150)
    email: EmailStr
    password: str = Field(min_length=12)
    role: Literal["CUSTOMER", "QA_ENGINEER", "ADMIN"]
    tenant_id: UUID | None = None


class UserPatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=12)


class UserStatus(BaseModel):
    status: Literal["ACTIVE", "INACTIVE", "SUSPENDED"]


class UserRole(BaseModel):
    role: Literal["CUSTOMER", "QA_ENGINEER", "ADMIN"]
    tenant_id: UUID | None = None


class TicketCreate(BaseModel):
    title: str = Field(min_length=1, max_length=250)
    description: str = Field(min_length=1)
    tenant_id: UUID | None = None
    project_id: UUID | None = None
    affected_module: str | None = None
    expected_behavior: str | None = None
    actual_behavior: str | None = None
    reproduction_steps: list[Any] = Field(default_factory=list)


class TicketPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    status: Literal["RECEIVED", "TRIAGING", "INVESTIGATING", "AWAITING_INFORMATION", "REPRODUCED", "REPAIRING", "VERIFYING", "AWAITING_REVIEW", "DEPLOYED", "RESOLVED", "ESCALATED", "CLOSED"] | None = None
    assigned_to: UUID | None = None
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = None
    classification: Literal["UNCLASSIFIED", "SUSPECTED_BUG", "CONFIRMED_BUG", "FEATURE_REQUEST", "USAGE_QUESTION", "CONFIGURATION_ISSUE", "REQUIREMENT_CONFLICT", "INSUFFICIENT_INFORMATION", "DUPLICATE", "NOT_REPRODUCIBLE"] | None = None
    resolution_summary: str | None = None


class MessageCreate(BaseModel):
    message: str = Field(min_length=1)
    visibility: Literal["PUBLIC", "INTERNAL"] = "PUBLIC"
    message_type: Literal["COMMENT", "CLARIFICATION_RESPONSE", "INTERNAL_NOTE"] = "COMMENT"


class RequirementCreate(BaseModel):
    requirement_key: str = Field(min_length=1, max_length=60)
    tenant_id: UUID | None = None
    organization_id: UUID | None = None
    project_id: UUID | None = None
    scope: Literal["GLOBAL", "TENANT", "ORGANIZATION", "PROJECT", "CUSTOMER"]
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    module: str = Field(min_length=1)
    business_rule: str = Field(min_length=1)
    expected_behavior: str = Field(min_length=1)
    acceptance_criteria: list[Any] = Field(min_length=1)
    source_type: Literal["CUSTOMER_TICKET", "APPROVED_SPECIFICATION", "ACCEPTANCE_CRITERIA", "ADMIN_DEFINED"]
    source_ticket_id: UUID | None = None
    source_reference: str | None = None
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"

    @model_validator(mode="after")
    def scope_matches_tenant(self):
        if self.scope in ("TENANT", "CUSTOMER") and self.tenant_id is None:
            raise ValueError("customer scope requires tenant_id")
        if self.scope == "GLOBAL" and self.tenant_id is not None:
            raise ValueError("global scope forbids tenant_id")
        if self.scope == "ORGANIZATION" and self.organization_id is None:
            raise ValueError("organization scope requires organization_id")
        if self.scope == "PROJECT" and self.project_id is None:
            raise ValueError("project scope requires project_id")
        if self.scope in ("GLOBAL", "TENANT", "CUSTOMER") and (self.organization_id is not None or self.project_id is not None):
            raise ValueError("legacy/global customer scopes cannot include organization or project IDs")
        return self


class Approval(BaseModel):
    notes: str = Field(min_length=1)


class Retirement(BaseModel):
    reason: str = Field(min_length=1)


class TestCaseCreate(BaseModel):
    test_case_key: str = Field(min_length=1, max_length=60)
    title: str = Field(min_length=1)
    description: str | None = None
    test_type: Literal["UNIT", "INTEGRATION", "API", "E2E", "BUSINESS_INVARIANT", "SECURITY_INVARIANT"]
    test_steps: list[Any] = Field(min_length=1)
    expected_result: dict[str, Any] = Field(min_length=1)
    preconditions: dict[str, Any] = Field(default_factory=dict)
    input_data: dict[str, Any] = Field(default_factory=dict)
    is_protected: bool = True


class Claim(BaseModel):
    worker_id: str = Field(min_length=1, max_length=150)


class Lease(BaseModel):
    lease_token: UUID


class Progress(Lease):
    progress_percentage: int = Field(ge=0, le=100)
    current_step: str | None = None
    checkpoint_reference: str | None = None


class Completion(Lease):
    result_payload: dict[str, Any] = Field(default_factory=dict)
    omega_run_id: str | None = None
    checkpoint_reference: str | None = None


class Failure(Lease):
    error_code: str = Field(max_length=100)
    error_message: str = Field(max_length=500)


class Deferral(Lease):
    error_code: str = Field(max_length=100)
    error_message: str = Field(max_length=500)
    scheduled_at: str


class WorkerEvent(Lease):
    source_event_id: str = Field(min_length=1, max_length=200)
    action: str = Field(min_length=1, max_length=100)
    details: dict[str, Any] = Field(default_factory=dict)
