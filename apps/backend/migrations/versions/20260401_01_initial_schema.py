"""Freeze the eight Phase 01 tables and their constraints.

Revision ID: 20260401_01
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "20260401_01"
down_revision = None
branch_labels = None
depends_on = None

# Historical values are deliberately local to this revision. Changing an ORM
# enum or field later must not change the schema created by this migration.
ENUMS = {
    "tenant_status": ("ACTIVE", "SUSPENDED", "ARCHIVED"),
    "user_role": ("CUSTOMER", "QA_ENGINEER", "ADMIN"),
    "user_status": ("ACTIVE", "INACTIVE", "SUSPENDED"),
    "ticket_category": ("UNCLASSIFIED", "BUG", "FEATURE_REQUEST", "SUPPORT_QUESTION", "CONFIGURATION", "REQUIREMENT_CONFLICT", "OTHER"),
    "ticket_classification": ("UNCLASSIFIED", "SUSPECTED_BUG", "CONFIRMED_BUG", "FEATURE_REQUEST", "USAGE_QUESTION", "CONFIGURATION_ISSUE", "REQUIREMENT_CONFLICT", "INSUFFICIENT_INFORMATION", "DUPLICATE", "NOT_REPRODUCIBLE"),
    "ticket_priority": ("LOW", "MEDIUM", "HIGH", "CRITICAL"),
    "ticket_status": ("RECEIVED", "TRIAGING", "INVESTIGATING", "AWAITING_INFORMATION", "REPRODUCED", "REPAIRING", "VERIFYING", "AWAITING_REVIEW", "DEPLOYED", "RESOLVED", "ESCALATED", "CLOSED"),
    "ticket_source": ("CUSTOMER_PORTAL", "ADMIN_PORTAL", "API"),
    "message_author": ("CUSTOMER", "STAFF", "AGENT", "SYSTEM"),
    "message_type": ("COMMENT", "CLARIFICATION_REQUEST", "CLARIFICATION_RESPONSE", "STATUS_UPDATE", "INTERNAL_NOTE", "RESOLUTION_UPDATE"),
    "message_visibility": ("PUBLIC", "INTERNAL"),
    "requirement_scope": ("GLOBAL", "TENANT"),
    "requirement_status": ("PROPOSED", "ACTIVE", "SUPERSEDED", "RETIRED"),
    "requirement_source": ("CUSTOMER_TICKET", "APPROVED_SPECIFICATION", "ACCEPTANCE_CRITERIA", "ADMIN_DEFINED"),
    "test_type": ("UNIT", "INTEGRATION", "API", "E2E", "BUSINESS_INVARIANT", "SECURITY_INVARIANT"),
    "test_status": ("DRAFT", "ACTIVE", "SUPERSEDED", "RETIRED"),
    "job_type": ("TICKET_INVESTIGATION", "REGRESSION_ANALYSIS", "REQUIREMENT_VALIDATION", "REPAIR_REQUEST", "QUALITY_VERIFICATION"),
    "job_status": ("PENDING", "CLAIMED", "RUNNING", "WAITING_FOR_INFORMATION", "RETRY_PENDING", "COMPLETED", "FAILED", "CANCELLED"),
    "audit_actor": ("USER", "AGENT", "SYSTEM"),
    "audit_severity": ("INFO", "WARNING", "ERROR", "CRITICAL"),
}


def _uuid(name: str, required: bool = False) -> sa.Column:
    return sa.Column(name, sa.Uuid(as_uuid=True), nullable=not required)


def _foreign(table: str, column: str, target: str, required: bool = False, ondelete: str = "RESTRICT") -> sa.Column:
    return sa.Column(
        column, sa.Uuid(as_uuid=True),
        sa.ForeignKey(f"{target}.id", name=f"fk_{table}_{column}_{target}", ondelete=ondelete),
        nullable=not required,
    )


def _datetime(name: str, required: bool = False) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), nullable=not required,
        server_default=sa.func.current_timestamp() if required else None,
    )


def _json(name: str, required: bool = False) -> sa.Column:
    return sa.Column(name, sa.JSON(none_as_null=True), nullable=not required)


def _enum(table: str, column: str, kind: str, default: str | None = None) -> tuple[sa.Column, sa.CheckConstraint]:
    quoted = ", ".join(f"'{value}'" for value in ENUMS[kind])
    return (
        sa.Column(column, sa.String(48), nullable=False, server_default=default),
        sa.CheckConstraint(f"{column} IN ({quoted})", name=sa.schema.conv(f"ck_{table}_{kind}")),
    )


def _table(name: str, *fields: sa.Column | sa.Constraint) -> None:
    op.create_table(
        name,
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        *fields,
        sa.PrimaryKeyConstraint("id", name=f"pk_{name}"),
    )


def upgrade() -> None:
    _table(
        "tenants",
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("slug", sa.String(100), nullable=False),
        sa.Column("contact_email", sa.String(255)),
        sa.Column("description", sa.Text()),
        sa.Column("industry", sa.String(100)),
        *_enum("tenants", "status", "tenant_status", "ACTIVE"),
        _json("configuration", required=True),
        _datetime("created_at", required=True),
        _datetime("updated_at", required=True),
        sa.UniqueConstraint("slug", name="uq_tenants_slug"),
    )
    _table(
        "users",
        _foreign("users", "tenant_id", "tenants"),
        sa.Column("full_name", sa.String(150), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        *_enum("users", "role", "user_role"),
        *_enum("users", "status", "user_status", "ACTIVE"),
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        _datetime("last_login_at"),
        _datetime("created_at", required=True),
        _datetime("updated_at", required=True),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint("(role = 'CUSTOMER' AND tenant_id IS NOT NULL) OR (role IN ('QA_ENGINEER', 'ADMIN') AND tenant_id IS NULL)", name=sa.schema.conv("ck_users_role_tenant_scope")),
    )
    op.create_index("ix_users_tenant_id_status", "users", ["tenant_id", "status"])
    _table(
        "tickets",
        sa.Column("ticket_number", sa.String(40), nullable=False),
        _foreign("tickets", "tenant_id", "tenants", required=True),
        _foreign("tickets", "created_by", "users", required=True),
        _foreign("tickets", "assigned_to", "users", ondelete="SET NULL"),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("affected_module", sa.String(150)),
        *_enum("tickets", "category", "ticket_category", "UNCLASSIFIED"),
        *_enum("tickets", "classification", "ticket_classification", "UNCLASSIFIED"),
        *_enum("tickets", "priority", "ticket_priority", "MEDIUM"),
        *_enum("tickets", "status", "ticket_status", "RECEIVED"),
        *_enum("tickets", "source", "ticket_source", "CUSTOMER_PORTAL"),
        sa.Column("expected_behavior", sa.Text()),
        sa.Column("actual_behavior", sa.Text()),
        _json("reproduction_steps", required=True),
        _json("environment_details", required=True),
        sa.Column("affected_version", sa.String(100)),
        sa.Column("resolution_summary", sa.Text()),
        _datetime("resolved_at"),
        _datetime("closed_at"),
        _datetime("created_at", required=True),
        _datetime("updated_at", required=True),
        sa.UniqueConstraint("ticket_number", name="uq_tickets_ticket_number"),
    )
    op.create_index("ix_tickets_tenant_id_status_created_at", "tickets", ["tenant_id", "status", "created_at"])
    op.create_index("ix_tickets_assigned_to_status", "tickets", ["assigned_to", "status"])
    _table(
        "ticket_messages",
        _foreign("ticket_messages", "ticket_id", "tickets", required=True),
        _foreign("ticket_messages", "author_user_id", "users", ondelete="SET NULL"),
        *_enum("ticket_messages", "author_type", "message_author"),
        sa.Column("author_agent", sa.String(150)),
        sa.Column("message", sa.Text(), nullable=False),
        *_enum("ticket_messages", "message_type", "message_type", "COMMENT"),
        *_enum("ticket_messages", "visibility", "message_visibility", "PUBLIC"),
        _json("metadata_json", required=True),
        _datetime("created_at", required=True),
    )
    op.create_index("ix_ticket_messages_ticket_id_created_at", "ticket_messages", ["ticket_id", "created_at"])
    _table(
        "requirements",
        sa.Column("requirement_key", sa.String(60), nullable=False),
        _foreign("requirements", "tenant_id", "tenants"),
        *_enum("requirements", "scope", "requirement_scope"),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("module", sa.String(150)),
        sa.Column("business_rule", sa.Text(), nullable=False),
        sa.Column("expected_behavior", sa.Text(), nullable=False),
        _json("acceptance_criteria", required=True),
        *_enum("requirements", "priority", "ticket_priority", "MEDIUM"),
        *_enum("requirements", "status", "requirement_status", "PROPOSED"),
        *_enum("requirements", "source_type", "requirement_source"),
        _foreign("requirements", "source_ticket_id", "tickets"),
        sa.Column("source_reference", sa.String(255)),
        sa.Column("version", sa.Integer(), nullable=False),
        _foreign("requirements", "supersedes_id", "requirements"),
        _foreign("requirements", "created_by", "users", required=True),
        _foreign("requirements", "approved_by", "users"),
        sa.Column("approval_notes", sa.Text()),
        _datetime("approved_at"),
        _datetime("effective_from"),
        _foreign("requirements", "retired_by", "users"),
        _datetime("retired_at"),
        sa.Column("retirement_reason", sa.Text()),
        _datetime("created_at", required=True),
        _datetime("updated_at", required=True),
        sa.UniqueConstraint("requirement_key", "version", name="uq_requirements_requirement_key_version"),
        sa.CheckConstraint("version > 0", name=sa.schema.conv("ck_requirements_positive_version")),
        sa.CheckConstraint("(scope = 'GLOBAL' AND tenant_id IS NULL) OR (scope = 'TENANT' AND tenant_id IS NOT NULL)", name=sa.schema.conv("ck_requirements_valid_scope")),
        sa.CheckConstraint("status <> 'ACTIVE' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)", name=sa.schema.conv("ck_requirements_active_approval")),
    )
    op.create_index(
        "ix_requirements_active_key", "requirements", ["requirement_key"], unique=True,
        sqlite_where=sa.text("status = 'ACTIVE'"), postgresql_where=sa.text("status = 'ACTIVE'"),
    )
    op.create_index("ix_requirements_tenant_id_status", "requirements", ["tenant_id", "status"])
    _table(
        "test_cases",
        sa.Column("test_case_key", sa.String(60), nullable=False),
        _foreign("test_cases", "requirement_id", "requirements", required=True),
        sa.Column("version", sa.Integer(), nullable=False),
        _foreign("test_cases", "supersedes_id", "test_cases"),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        *_enum("test_cases", "test_type", "test_type"),
        *_enum("test_cases", "priority", "ticket_priority", "MEDIUM"),
        _json("preconditions"),
        _json("test_steps", required=True),
        _json("input_data"),
        _json("expected_result", required=True),
        sa.Column("test_file_path", sa.String(512)),
        sa.Column("test_function_name", sa.String(255)),
        sa.Column("is_protected", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        *_enum("test_cases", "status", "test_status", "DRAFT"),
        _foreign("test_cases", "created_by", "users", required=True),
        _foreign("test_cases", "approved_by", "users"),
        _datetime("approved_at"),
        _datetime("created_at", required=True),
        _datetime("updated_at", required=True),
        sa.UniqueConstraint("test_case_key", "version", name="uq_test_cases_test_case_key_version"),
        sa.CheckConstraint("version > 0", name=sa.schema.conv("ck_test_cases_positive_version")),
        sa.CheckConstraint("status <> 'ACTIVE' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)", name=sa.schema.conv("ck_test_cases_active_approval")),
    )
    op.create_index(
        "ix_test_cases_active_key", "test_cases", ["test_case_key"], unique=True,
        sqlite_where=sa.text("status = 'ACTIVE'"), postgresql_where=sa.text("status = 'ACTIVE'"),
    )
    op.create_index("ix_test_cases_requirement_id_status", "test_cases", ["requirement_id", "status"])
    _table(
        "agent_jobs",
        _foreign("agent_jobs", "ticket_id", "tickets", required=True),
        *_enum("agent_jobs", "job_type", "job_type", "TICKET_INVESTIGATION"),
        *_enum("agent_jobs", "status", "job_status", "PENDING"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default=sa.text("50")),
        sa.Column("idempotency_key", sa.String(255), nullable=False),
        sa.Column("assigned_agent", sa.String(150)),
        sa.Column("worker_id", sa.String(150)),
        _uuid("lease_token"),
        _datetime("lease_expires_at"),
        _datetime("heartbeat_at"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default=sa.text("3")),
        sa.Column("progress_percentage", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("current_step", sa.String(255)),
        _json("input_payload", required=True),
        _json("result_payload"),
        sa.Column("error_code", sa.String(100)),
        sa.Column("error_message", sa.Text()),
        sa.Column("omega_run_id", sa.String(255)),
        sa.Column("checkpoint_reference", sa.String(512)),
        _datetime("scheduled_at", required=True),
        _datetime("claimed_at"),
        _datetime("started_at"),
        _datetime("completed_at"),
        _datetime("created_at", required=True),
        _datetime("updated_at", required=True),
        sa.UniqueConstraint("idempotency_key", name="uq_agent_jobs_idempotency_key"),
        sa.CheckConstraint("priority BETWEEN 0 AND 100", name=sa.schema.conv("ck_agent_jobs_priority_range")),
        sa.CheckConstraint("attempt_count >= 0 AND max_attempts > 0", name=sa.schema.conv("ck_agent_jobs_valid_attempts")),
        sa.CheckConstraint("progress_percentage BETWEEN 0 AND 100", name=sa.schema.conv("ck_agent_jobs_progress_range")),
    )
    op.create_index("ix_agent_jobs_status_scheduled_at", "agent_jobs", ["status", "scheduled_at"])
    op.create_index("ix_agent_jobs_lease_expires_at", "agent_jobs", ["lease_expires_at"])
    op.create_index("ix_agent_jobs_ticket_id_created_at", "agent_jobs", ["ticket_id", "created_at"])
    _table(
        "audit_events",
        _foreign("audit_events", "tenant_id", "tenants"),
        _foreign("audit_events", "ticket_id", "tickets"),
        _foreign("audit_events", "job_id", "agent_jobs"),
        _foreign("audit_events", "actor_user_id", "users", ondelete="SET NULL"),
        *_enum("audit_events", "actor_type", "audit_actor"),
        sa.Column("actor_name", sa.String(150)),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("entity_type", sa.String(120), nullable=False),
        _uuid("entity_id"),
        _json("previous_state"),
        _json("new_state"),
        _json("details"),
        *_enum("audit_events", "severity", "audit_severity", "INFO"),
        sa.Column("correlation_id", sa.String(255)),
        sa.Column("source_event_id", sa.String(255)),
        _datetime("created_at", required=True),
        sa.UniqueConstraint("source_event_id", name="uq_audit_events_source_event_id"),
    )
    op.create_index("ix_audit_events_tenant_id_created_at", "audit_events", ["tenant_id", "created_at"])
    op.create_index("ix_audit_events_ticket_id_created_at", "audit_events", ["ticket_id", "created_at"])
    op.create_index("ix_audit_events_job_id_created_at", "audit_events", ["job_id", "created_at"])


def downgrade() -> None:
    """Drop in reverse dependency order, including explicit indexes."""
    for name in (
        "ix_audit_events_job_id_created_at", "ix_audit_events_ticket_id_created_at", "ix_audit_events_tenant_id_created_at",
    ):
        op.drop_index(name, table_name="audit_events")
    op.drop_table("audit_events")
    for name in (
        "ix_agent_jobs_ticket_id_created_at", "ix_agent_jobs_lease_expires_at", "ix_agent_jobs_status_scheduled_at",
    ):
        op.drop_index(name, table_name="agent_jobs")
    op.drop_table("agent_jobs")
    op.drop_index("ix_test_cases_requirement_id_status", table_name="test_cases")
    op.drop_index("ix_test_cases_active_key", table_name="test_cases")
    op.drop_table("test_cases")
    op.drop_index("ix_requirements_tenant_id_status", table_name="requirements")
    op.drop_index("ix_requirements_active_key", table_name="requirements")
    op.drop_table("requirements")
    op.drop_index("ix_ticket_messages_ticket_id_created_at", table_name="ticket_messages")
    op.drop_table("ticket_messages")
    op.drop_index("ix_tickets_assigned_to_status", table_name="tickets")
    op.drop_index("ix_tickets_tenant_id_status_created_at", table_name="tickets")
    op.drop_table("tickets")
    op.drop_index("ix_users_tenant_id_status", table_name="users")
    op.drop_table("users")
    op.drop_table("tenants")
