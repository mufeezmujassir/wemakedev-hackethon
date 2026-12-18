"""Phase 01 customer-aware SQLAlchemy persistence model."""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
    validates,
)
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    """Normalize bound datetimes to UTC and restore tzinfo lost by SQLite."""
    impl = DateTime
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(DateTime(timezone=True))

    def process_bind_param(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timezone-aware datetime required")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def enum_type(name: str, *values: str) -> SAEnum:
    """Uppercase string values backed by a named portable CHECK constraint."""
    return SAEnum(*values, name=name, native_enum=False, create_constraint=True, length=48)


TENANT_STATUS = enum_type("tenant_status", "ACTIVE", "SUSPENDED", "ARCHIVED")
USER_ROLE = enum_type("user_role", "CUSTOMER", "QA_ENGINEER", "ADMIN")
USER_STATUS = enum_type("user_status", "ACTIVE", "INACTIVE", "SUSPENDED")
TICKET_CATEGORY = enum_type("ticket_category", "UNCLASSIFIED", "BUG", "FEATURE_REQUEST", "SUPPORT_QUESTION", "CONFIGURATION", "REQUIREMENT_CONFLICT", "OTHER")
TICKET_CLASSIFICATION = enum_type("ticket_classification", "UNCLASSIFIED", "SUSPECTED_BUG", "CONFIRMED_BUG", "FEATURE_REQUEST", "USAGE_QUESTION", "CONFIGURATION_ISSUE", "REQUIREMENT_CONFLICT", "INSUFFICIENT_INFORMATION", "DUPLICATE", "NOT_REPRODUCIBLE")
TICKET_PRIORITY = enum_type("ticket_priority", "LOW", "MEDIUM", "HIGH", "CRITICAL")
TICKET_STATUS = enum_type("ticket_status", "RECEIVED", "TRIAGING", "INVESTIGATING", "AWAITING_INFORMATION", "REPRODUCED", "REPAIRING", "VERIFYING", "AWAITING_REVIEW", "DEPLOYED", "RESOLVED", "ESCALATED", "CLOSED")
TICKET_SOURCE = enum_type("ticket_source", "CUSTOMER_PORTAL", "ADMIN_PORTAL", "API")
MESSAGE_AUTHOR = enum_type("message_author", "CUSTOMER", "STAFF", "AGENT", "SYSTEM")
MESSAGE_TYPE = enum_type("message_type", "COMMENT", "CLARIFICATION_REQUEST", "CLARIFICATION_RESPONSE", "STATUS_UPDATE", "INTERNAL_NOTE", "RESOLUTION_UPDATE")
MESSAGE_VISIBILITY = enum_type("message_visibility", "PUBLIC", "INTERNAL")
REQUIREMENT_SCOPE = enum_type("requirement_scope", "GLOBAL", "TENANT", "ORGANIZATION", "PROJECT", "CUSTOMER")
OrganizationStatus = enum_type("organization_status", "ACTIVE", "SUSPENDED", "ARCHIVED")
ProjectStatus = enum_type("project_status", "ACTIVE", "ARCHIVED")
ExecutionPolicy = enum_type("execution_policy", "BUG_FIX_ONLY")
RepositoryProvider = enum_type("repository_provider", "LOCAL_WORKSPACE", "GITHUB", "GIT")
RepositoryStatus = enum_type("repository_status", "ACTIVE", "REVOKED", "ARCHIVED")
RunnerType = enum_type("runner_type", "PYTEST", "NPM_TEST", "VITEST")
ProfileStatus = enum_type("profile_status", "DRAFT", "ACTIVE", "RETIRED")
REQUIREMENT_STATUS = enum_type("requirement_status", "PROPOSED", "ACTIVE", "SUPERSEDED", "RETIRED")
REQUIREMENT_SOURCE = enum_type("requirement_source", "CUSTOMER_TICKET", "APPROVED_SPECIFICATION", "ACCEPTANCE_CRITERIA", "ADMIN_DEFINED")
TEST_TYPE = enum_type("test_type", "UNIT", "INTEGRATION", "API", "E2E", "BUSINESS_INVARIANT", "SECURITY_INVARIANT")
TEST_STATUS = enum_type("test_status", "DRAFT", "ACTIVE", "SUPERSEDED", "RETIRED")
JOB_TYPE = enum_type("job_type", "TICKET_INVESTIGATION", "REGRESSION_ANALYSIS", "REQUIREMENT_VALIDATION", "REPAIR_REQUEST", "QUALITY_VERIFICATION")
JOB_STATUS = enum_type("job_status", "PENDING", "CLAIMED", "RUNNING", "WAITING_FOR_INFORMATION", "RETRY_PENDING", "COMPLETED", "FAILED", "CANCELLED")
AUDIT_ACTOR = enum_type("audit_actor", "USER", "AGENT", "SYSTEM")
AUDIT_SEVERITY = enum_type("audit_severity", "INFO", "WARNING", "ERROR", "CRITICAL")


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    })


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, server_default=func.current_timestamp())
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.current_timestamp())


class Tenant(TimestampMixin, Base):
    __tablename__ = "tenants"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    contact_email: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    industry: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(TENANT_STATUS, nullable=False, default="ACTIVE", server_default="ACTIVE")
    configuration: Mapped[dict] = mapped_column(JSON(none_as_null=True), nullable=False, default=dict)

    users: Mapped[list[User]] = relationship(back_populates="tenant")
    tickets: Mapped[list[Ticket]] = relationship(back_populates="tenant")
    requirements: Mapped[list[Requirement]] = relationship(back_populates="tenant")


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("(role = 'CUSTOMER' AND tenant_id IS NOT NULL) OR (role IN ('QA_ENGINEER', 'ADMIN') AND tenant_id IS NULL)", name="role_tenant_scope"),
        Index("ix_users_tenant_id_status", "tenant_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"))
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(USER_ROLE, nullable=False)
    status: Mapped[str] = mapped_column(USER_STATUS, nullable=False, default="ACTIVE", server_default="ACTIVE")
    email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("0"))
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    tenant: Mapped[Tenant | None] = relationship(back_populates="users")
    created_tickets: Mapped[list[Ticket]] = relationship(back_populates="creator", foreign_keys="Ticket.created_by")
    assigned_tickets: Mapped[list[Ticket]] = relationship(back_populates="assignee", foreign_keys="Ticket.assigned_to")


class Ticket(TimestampMixin, Base):
    __tablename__ = "tickets"
    __table_args__ = (
        Index("ix_tickets_tenant_id_status_created_at", "tenant_id", "status", "created_at"),
        Index("ix_tickets_assigned_to_status", "assigned_to", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    ticket_number: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False)
    organization_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"))
    project_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"))
    created_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    assigned_to: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    affected_module: Mapped[str | None] = mapped_column(String(150))
    category: Mapped[str] = mapped_column(TICKET_CATEGORY, nullable=False, default="UNCLASSIFIED", server_default="UNCLASSIFIED")
    classification: Mapped[str] = mapped_column(TICKET_CLASSIFICATION, nullable=False, default="UNCLASSIFIED", server_default="UNCLASSIFIED")
    priority: Mapped[str] = mapped_column(TICKET_PRIORITY, nullable=False, default="MEDIUM", server_default="MEDIUM")
    status: Mapped[str] = mapped_column(TICKET_STATUS, nullable=False, default="RECEIVED", server_default="RECEIVED")
    source: Mapped[str] = mapped_column(TICKET_SOURCE, nullable=False, default="CUSTOMER_PORTAL", server_default="CUSTOMER_PORTAL")
    expected_behavior: Mapped[str | None] = mapped_column(Text)
    actual_behavior: Mapped[str | None] = mapped_column(Text)
    reproduction_steps: Mapped[list] = mapped_column(JSON(none_as_null=True), nullable=False, default=list)
    environment_details: Mapped[dict] = mapped_column(JSON(none_as_null=True), nullable=False, default=dict)
    affected_version: Mapped[str | None] = mapped_column(String(100))
    resolution_summary: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    tenant: Mapped[Tenant] = relationship(back_populates="tickets")
    creator: Mapped[User] = relationship(back_populates="created_tickets", foreign_keys=[created_by])
    assignee: Mapped[User | None] = relationship(back_populates="assigned_tickets", foreign_keys=[assigned_to])
    messages: Mapped[list[TicketMessage]] = relationship(back_populates="ticket", order_by="TicketMessage.created_at")
    agent_jobs: Mapped[list[AgentJob]] = relationship(back_populates="ticket")
    audit_events: Mapped[list[AuditEvent]] = relationship(back_populates="ticket")


class TicketMessage(Base):
    __tablename__ = "ticket_messages"
    __table_args__ = (Index("ix_ticket_messages_ticket_id_created_at", "ticket_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    ticket_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("tickets.id", ondelete="RESTRICT"), nullable=False)
    author_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    author_type: Mapped[str] = mapped_column(MESSAGE_AUTHOR, nullable=False)
    author_agent: Mapped[str | None] = mapped_column(String(150))
    message: Mapped[str] = mapped_column(Text, nullable=False)
    message_type: Mapped[str] = mapped_column(MESSAGE_TYPE, nullable=False, default="COMMENT", server_default="COMMENT")
    visibility: Mapped[str] = mapped_column(MESSAGE_VISIBILITY, nullable=False, default="PUBLIC", server_default="PUBLIC")
    metadata_json: Mapped[dict] = mapped_column(JSON(none_as_null=True), nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, server_default=func.current_timestamp())

    ticket: Mapped[Ticket] = relationship(back_populates="messages")
    author: Mapped[User | None] = relationship()


class Requirement(TimestampMixin, Base):
    __tablename__ = "requirements"
    __table_args__ = (
        UniqueConstraint("requirement_key", "version"),
        CheckConstraint("version > 0", name="positive_version"),
        CheckConstraint("(scope = 'GLOBAL' AND tenant_id IS NULL) OR (scope = 'TENANT' AND tenant_id IS NOT NULL) OR (scope = 'ORGANIZATION' AND organization_id IS NOT NULL AND tenant_id IS NULL) OR (scope = 'PROJECT' AND project_id IS NOT NULL) OR (scope = 'CUSTOMER' AND tenant_id IS NOT NULL)", name="valid_scope"),
        CheckConstraint("status <> 'ACTIVE' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)", name="active_approval"),
        Index("ix_requirements_active_key", "requirement_key", unique=True,
              sqlite_where=text("status = 'ACTIVE'"), postgresql_where=text("status = 'ACTIVE'")),
        Index("ix_requirements_tenant_id_status", "tenant_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    requirement_key: Mapped[str] = mapped_column(String(60), nullable=False)
    tenant_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"))
    organization_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"))
    project_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"))
    scope: Mapped[str] = mapped_column(REQUIREMENT_SCOPE, nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    module: Mapped[str | None] = mapped_column(String(150))
    business_rule: Mapped[str] = mapped_column(Text, nullable=False)
    expected_behavior: Mapped[str] = mapped_column(Text, nullable=False)
    acceptance_criteria: Mapped[list] = mapped_column(JSON(none_as_null=True), nullable=False)
    priority: Mapped[str] = mapped_column(TICKET_PRIORITY, nullable=False, default="MEDIUM", server_default="MEDIUM")
    status: Mapped[str] = mapped_column(REQUIREMENT_STATUS, nullable=False, default="PROPOSED", server_default="PROPOSED")
    source_type: Mapped[str] = mapped_column(REQUIREMENT_SOURCE, nullable=False)
    source_ticket_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("tickets.id", ondelete="RESTRICT"))
    source_reference: Mapped[str | None] = mapped_column(String(255))
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    supersedes_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("requirements.id", ondelete="RESTRICT"))
    created_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    approved_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    approval_notes: Mapped[str | None] = mapped_column(Text)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    effective_from: Mapped[datetime | None] = mapped_column(UTCDateTime())
    retired_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    retired_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    retirement_reason: Mapped[str | None] = mapped_column(Text)

    @validates("acceptance_criteria")
    def validate_acceptance_criteria(self, key: str, value: list) -> list:
        if not isinstance(value, list) or not value:
            raise ValueError("acceptance_criteria must be a nonempty list")
        return value

    tenant: Mapped[Tenant | None] = relationship(back_populates="requirements")
    source_ticket: Mapped[Ticket | None] = relationship(foreign_keys=[source_ticket_id])
    supersedes: Mapped[Requirement | None] = relationship(remote_side=[id], foreign_keys=[supersedes_id], back_populates="subsequent_versions")
    subsequent_versions: Mapped[list[Requirement]] = relationship(back_populates="supersedes", foreign_keys=[supersedes_id])
    creator: Mapped[User] = relationship(foreign_keys=[created_by])
    approver: Mapped[User | None] = relationship(foreign_keys=[approved_by])
    retiree: Mapped[User | None] = relationship(foreign_keys=[retired_by])
    test_cases: Mapped[list[TestCase]] = relationship(back_populates="requirement")


class TestCase(TimestampMixin, Base):
    __tablename__ = "test_cases"
    __table_args__ = (
        UniqueConstraint("test_case_key", "version"),
        CheckConstraint("version > 0", name="positive_version"),
        CheckConstraint("status <> 'ACTIVE' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)", name="active_approval"),
        Index("ix_test_cases_active_key", "test_case_key", unique=True,
              sqlite_where=text("status = 'ACTIVE'"), postgresql_where=text("status = 'ACTIVE'")),
        Index("ix_test_cases_requirement_id_status", "requirement_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    test_case_key: Mapped[str] = mapped_column(String(60), nullable=False)
    requirement_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("requirements.id", ondelete="RESTRICT"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    supersedes_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("test_cases.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    test_type: Mapped[str] = mapped_column(TEST_TYPE, nullable=False)
    priority: Mapped[str] = mapped_column(TICKET_PRIORITY, nullable=False, default="MEDIUM", server_default="MEDIUM")
    preconditions: Mapped[list | None] = mapped_column(JSON(none_as_null=True))
    test_steps: Mapped[list] = mapped_column(JSON(none_as_null=True), nullable=False)
    input_data: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    expected_result: Mapped[dict | list] = mapped_column(JSON(none_as_null=True), nullable=False)
    test_file_path: Mapped[str | None] = mapped_column(String(512))
    test_function_name: Mapped[str | None] = mapped_column(String(255))
    is_protected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("1"))
    status: Mapped[str] = mapped_column(TEST_STATUS, nullable=False, default="DRAFT", server_default="DRAFT")
    created_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    approved_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    requirement: Mapped[Requirement] = relationship(back_populates="test_cases")
    supersedes: Mapped[TestCase | None] = relationship(remote_side=[id], foreign_keys=[supersedes_id])
    creator: Mapped[User] = relationship(foreign_keys=[created_by])
    approver: Mapped[User | None] = relationship(foreign_keys=[approved_by])


class AgentJob(TimestampMixin, Base):
    __tablename__ = "agent_jobs"
    __table_args__ = (
        CheckConstraint("priority BETWEEN 0 AND 100", name="priority_range"),
        CheckConstraint("attempt_count >= 0 AND max_attempts > 0", name="valid_attempts"),
        CheckConstraint("progress_percentage BETWEEN 0 AND 100", name="progress_range"),
        Index("ix_agent_jobs_status_scheduled_at", "status", "scheduled_at"),
        Index("ix_agent_jobs_lease_expires_at", "lease_expires_at"),
        Index("ix_agent_jobs_ticket_id_created_at", "ticket_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    ticket_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("tickets.id", ondelete="RESTRICT"), nullable=False)
    organization_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"))
    project_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"))
    repository_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("project_repositories.id", ondelete="RESTRICT"))
    execution_profile_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("project_execution_profiles.id", ondelete="RESTRICT"))
    job_type: Mapped[str] = mapped_column(JOB_TYPE, nullable=False, default="TICKET_INVESTIGATION", server_default="TICKET_INVESTIGATION")
    status: Mapped[str] = mapped_column(JOB_STATUS, nullable=False, default="PENDING", server_default="PENDING")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=50, server_default=text("50"))
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    assigned_agent: Mapped[str | None] = mapped_column(String(150))
    worker_id: Mapped[str | None] = mapped_column(String(150))
    lease_token: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    lease_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    heartbeat_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3, server_default=text("3"))
    progress_percentage: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    current_step: Mapped[str | None] = mapped_column(String(255))
    input_payload: Mapped[dict] = mapped_column(JSON(none_as_null=True), nullable=False, default=dict)
    result_payload: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    error_code: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(Text)
    omega_run_id: Mapped[str | None] = mapped_column(String(255))
    checkpoint_reference: Mapped[str | None] = mapped_column(String(512))
    scheduled_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, server_default=func.current_timestamp())
    claimed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    ticket: Mapped[Ticket] = relationship(back_populates="agent_jobs")
    audit_events: Mapped[list[AuditEvent]] = relationship(back_populates="job")
    runs: Mapped[list[AgentRun]] = relationship(back_populates="job")


RUN_STATUS = enum_type("run_status", "PENDING", "RUNNING", "COMPLETED", "FAILED", "INTERRUPTED", "CANCELLED")
RUN_STAGE = enum_type("run_stage", "CONTEXT_LOADING", "TRIAGE", "INVESTIGATION", "VERIFICATION", "FINALIZING", "FINISHED")
STEP_STATUS = enum_type("step_status", "PENDING", "RUNNING", "COMPLETED", "FAILED", "INTERRUPTED", "CANCELLED")


class AgentRun(TimestampMixin, Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        UniqueConstraint("job_id", "run_number"),
        CheckConstraint("run_number > 0 AND recovery_count >= 0 AND total_steps >= 0 AND input_tokens >= 0 AND output_tokens >= 0", name="valid_counters"),
        Index("ix_agent_runs_job_active", "job_id", unique=True,
              sqlite_where=text("status IN ('PENDING', 'RUNNING')"),
              postgresql_where=text("status IN ('PENDING', 'RUNNING')")),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    job_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("agent_jobs.id", ondelete="RESTRICT"), nullable=False)
    run_number: Mapped[int] = mapped_column(Integer, nullable=False)
    recovery_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    total_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    worker_id: Mapped[str] = mapped_column(String(150), nullable=False)
    lease_token: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(RUN_STATUS, nullable=False, default="PENDING", server_default="PENDING")
    current_stage: Mapped[str] = mapped_column(RUN_STAGE, nullable=False, default="CONTEXT_LOADING", server_default="CONTEXT_LOADING")
    input_snapshot: Mapped[dict] = mapped_column(JSON(none_as_null=True), nullable=False)
    result: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    source_revision: Mapped[str | None] = mapped_column(String(120))
    source_tree_hash: Mapped[str | None] = mapped_column(String(64))
    organization_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"))
    project_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"))
    repository_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("project_repositories.id", ondelete="RESTRICT"))
    execution_profile_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("project_execution_profiles.id", ondelete="RESTRICT"))
    provider: Mapped[str | None] = mapped_column(String(120))
    model: Mapped[str | None] = mapped_column(String(120))
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    error_code: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(String(500))
    job: Mapped[AgentJob] = relationship(back_populates="runs")
    steps: Mapped[list[AgentExecutionStep]] = relationship(back_populates="run")
    evidence: Mapped[list[InvestigationEvidence]] = relationship(back_populates="run")


class AgentExecutionStep(TimestampMixin, Base):
    __tablename__ = "agent_execution_steps"
    __table_args__ = (
        UniqueConstraint("run_id", "step_key", "attempt_number"),
        CheckConstraint("attempt_number > 0 AND sequence_number > 0 AND duration_ms >= 0 AND input_tokens >= 0 AND output_tokens >= 0", name="valid_counters"),
        Index("ix_agent_execution_steps_run_sequence", "run_id", "sequence_number"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("agent_runs.id", ondelete="RESTRICT"), nullable=False)
    step_key: Mapped[str] = mapped_column(String(150), nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    agent_name: Mapped[str] = mapped_column(String(150), nullable=False)
    step_type: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(STEP_STATUS, nullable=False, default="PENDING", server_default="PENDING")
    input_summary: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    output_summary: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    validation_errors: Mapped[list | None] = mapped_column(JSON(none_as_null=True))
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    summary: Mapped[str | None] = mapped_column(String(2000))
    validation: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    checkpoint_reference: Mapped[str | None] = mapped_column(String(512))
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    run: Mapped[AgentRun] = relationship(back_populates="steps")
    evidence: Mapped[list[InvestigationEvidence]] = relationship(back_populates="step")


class InvestigationEvidence(Base):
    __tablename__ = "investigation_evidence"
    __table_args__ = (UniqueConstraint("run_id", "evidence_key"),
                      CheckConstraint("duration_ms IS NULL OR duration_ms >= 0", name="valid_duration"),
                      Index("ix_investigation_evidence_run_created", "run_id", "created_at"))

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("agent_runs.id", ondelete="RESTRICT"), nullable=False)
    step_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("agent_execution_steps.id", ondelete="RESTRICT"))
    requirement_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("requirements.id", ondelete="RESTRICT"))
    test_case_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("test_cases.id", ondelete="RESTRICT"))
    evidence_key: Mapped[str] = mapped_column(String(150), nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str | None] = mapped_column(String(250))
    summary: Mapped[str] = mapped_column(String(2000), nullable=False)
    tool_name: Mapped[str | None] = mapped_column(String(150))
    tool_arguments: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    stdout: Mapped[str | None] = mapped_column(String(4000))
    stderr: Mapped[str | None] = mapped_column(String(4000))
    source_revision: Mapped[str | None] = mapped_column(String(120))
    source_reference: Mapped[str | None] = mapped_column(String(512))
    actual_result: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    content: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    exit_code: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON(none_as_null=True), nullable=False, default=dict)
    collected_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, server_default=func.current_timestamp())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, server_default=func.current_timestamp())
    run: Mapped[AgentRun] = relationship(back_populates="evidence")
    step: Mapped[AgentExecutionStep | None] = relationship(back_populates="evidence")
    requirement: Mapped[Requirement | None] = relationship()
    test_case: Mapped[TestCase | None] = relationship()


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_tenant_id_created_at", "tenant_id", "created_at"),
        Index("ix_audit_events_ticket_id_created_at", "ticket_id", "created_at"),
        Index("ix_audit_events_job_id_created_at", "job_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"))
    ticket_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("tickets.id", ondelete="RESTRICT"))
    job_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("agent_jobs.id", ondelete="RESTRICT"))
    actor_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    actor_type: Mapped[str] = mapped_column(AUDIT_ACTOR, nullable=False)
    actor_name: Mapped[str | None] = mapped_column(String(150))
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(120), nullable=False)
    entity_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    previous_state: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    new_state: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    details: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    severity: Mapped[str] = mapped_column(AUDIT_SEVERITY, nullable=False, default="INFO", server_default="INFO")
    correlation_id: Mapped[str | None] = mapped_column(String(255))
    source_event_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now, server_default=func.current_timestamp())

    tenant: Mapped[Tenant | None] = relationship()
    ticket: Mapped[Ticket | None] = relationship(back_populates="audit_events")
    job: Mapped[AgentJob | None] = relationship(back_populates="audit_events")
    actor: Mapped[User | None] = relationship()
