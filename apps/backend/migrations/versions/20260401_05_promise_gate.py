"""Add auditable Customer Promise Gate evaluations and checks.

Revision ID: 20260401_05
Revises: 20260401_04
"""
import sqlalchemy as sa
from alembic import op

revision = "20260401_05"
down_revision = "20260401_04"
branch_labels = None
depends_on = None


def _time(name):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp())


def upgrade():
    op.create_table(
        "promise_gate_evaluations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("repository_id", sa.Uuid(as_uuid=True), sa.ForeignKey("project_repositories.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("execution_profile_id", sa.Uuid(as_uuid=True), sa.ForeignKey("project_execution_profiles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ticket_id", sa.Uuid(as_uuid=True), sa.ForeignKey("tickets.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), sa.ForeignKey("agent_jobs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("investigation_run_id", sa.Uuid(as_uuid=True), sa.ForeignKey("agent_runs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("evaluation_type", sa.String(24), nullable=False),
        sa.Column("candidate_reference", sa.String(512)),
        sa.Column("baseline_revision", sa.String(120)),
        sa.Column("baseline_source_tree_hash", sa.String(64)),
        sa.Column("candidate_revision", sa.String(120)),
        sa.Column("candidate_source_tree_hash", sa.String(64)),
        sa.Column("requirement_snapshot_hash", sa.String(64), nullable=False),
        sa.Column("requirement_snapshot", sa.JSON(), nullable=False),
        sa.Column("policy_version", sa.String(32), nullable=False, server_default="04.1"),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("decision", sa.String(24), nullable=False, server_default="INCONCLUSIVE"),
        sa.Column("decision_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("blocking_reasons", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("idempotency_key", sa.String(255), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        _time("created_at"), _time("updated_at"),
        sa.UniqueConstraint("idempotency_key", name="uq_promise_gate_evaluations_idempotency"),
    )
    op.create_index("ix_promise_gate_evaluations_project_created", "promise_gate_evaluations", ["project_id", "created_at"])
    op.create_index("ix_promise_gate_evaluations_ticket_created", "promise_gate_evaluations", ["ticket_id", "created_at"])
    op.create_table(
        "promise_gate_requirement_checks",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("evaluation_id", sa.Uuid(as_uuid=True), sa.ForeignKey("promise_gate_evaluations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requirement_id", sa.Uuid(as_uuid=True), sa.ForeignKey("requirements.id", ondelete="RESTRICT")),
        sa.Column("requirement_version_id", sa.Uuid(as_uuid=True), sa.ForeignKey("requirements.id", ondelete="RESTRICT")),
        sa.Column("customer_tenant_id", sa.Uuid(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="RESTRICT")),
        sa.Column("test_definition_id", sa.Uuid(as_uuid=True), sa.ForeignKey("test_cases.id", ondelete="RESTRICT")),
        sa.Column("check_type", sa.String(64), nullable=False),
        sa.Column("check_status", sa.String(32), nullable=False),
        sa.Column("baseline_result", sa.JSON()), sa.Column("candidate_result", sa.JSON()),
        sa.Column("evidence_ids", sa.JSON(), nullable=False),
        sa.Column("expected_behavior", sa.Text()), sa.Column("observed_behavior", sa.Text()),
        sa.Column("blocking", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("explanation", sa.Text(), nullable=False, server_default=""),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()),
        _time("created_at"), _time("updated_at"),
    )
    op.create_index("ix_promise_gate_checks_evaluation", "promise_gate_requirement_checks", ["evaluation_id"])


def downgrade():
    op.drop_index("ix_promise_gate_checks_evaluation", table_name="promise_gate_requirement_checks")
    op.drop_table("promise_gate_requirement_checks")
    op.drop_index("ix_promise_gate_evaluations_ticket_created", table_name="promise_gate_evaluations")
    op.drop_index("ix_promise_gate_evaluations_project_created", table_name="promise_gate_evaluations")
    op.drop_table("promise_gate_evaluations")
