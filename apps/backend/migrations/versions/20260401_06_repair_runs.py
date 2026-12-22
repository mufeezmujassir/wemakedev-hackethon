"""Add durable authorized repair runs and attempts.

Revision ID: 20260401_06
Revises: 20260401_05
"""
import sqlalchemy as sa
from alembic import op

revision = "20260401_06"
down_revision = "20260401_05"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("repair_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("repository_id", sa.Uuid(as_uuid=True), sa.ForeignKey("project_repositories.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("execution_profile_id", sa.Uuid(as_uuid=True), sa.ForeignKey("project_execution_profiles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("investigation_run_id", sa.Uuid(as_uuid=True), sa.ForeignKey("agent_runs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("pre_repair_gate_id", sa.Uuid(as_uuid=True), sa.ForeignKey("promise_gate_evaluations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), sa.ForeignKey("agent_jobs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="PENDING"),
        sa.Column("repair_attempt", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("baseline_revision", sa.String(120), nullable=False), sa.Column("baseline_source_tree_hash", sa.String(64), nullable=False),
        sa.Column("requirement_snapshot_hash", sa.String(64), nullable=False), sa.Column("workspace_reference", sa.String(1000)),
        sa.Column("candidate_branch", sa.String(255)), sa.Column("candidate_revision", sa.String(120)), sa.Column("candidate_source_tree_hash", sa.String(64)),
        sa.Column("coding_agent", sa.String(120)), sa.Column("coding_agent_version", sa.String(120)),
        sa.Column("post_repair_gate_id", sa.Uuid(as_uuid=True), sa.ForeignKey("promise_gate_evaluations.id", ondelete="RESTRICT")),
        sa.Column("final_outcome", sa.String(64)), sa.Column("error_code", sa.String(100)), sa.Column("error_message", sa.String(500)),
        sa.Column("repair_scope", sa.JSON(), nullable=False), sa.Column("started_at", sa.DateTime(timezone=True)), sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()),
    )
    op.create_index("ix_repair_runs_project_created", "repair_runs", ["project_id", "created_at"])
    op.create_table("repair_attempts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("repair_run_id", sa.Uuid(as_uuid=True), sa.ForeignKey("repair_runs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False), sa.Column("status", sa.String(32), nullable=False, server_default="PENDING"),
        sa.Column("prompt_hash", sa.String(64), nullable=False), sa.Column("coding_agent_exit_code", sa.Integer()),
        sa.Column("sanitized_stdout", sa.Text()), sa.Column("sanitized_stderr", sa.Text()), sa.Column("execution_duration_ms", sa.Integer()),
        sa.Column("changed_file_summary", sa.JSON()), sa.Column("candidate_revision", sa.String(120)), sa.Column("candidate_source_tree_hash", sa.String(64)),
        sa.Column("test_evidence_ids", sa.JSON(), nullable=False), sa.Column("promise_gate_id", sa.Uuid(as_uuid=True), sa.ForeignKey("promise_gate_evaluations.id", ondelete="RESTRICT")),
        sa.Column("error_code", sa.String(100)), sa.Column("started_at", sa.DateTime(timezone=True)), sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()),
        sa.UniqueConstraint("repair_run_id", "attempt_number", name="ix_repair_attempts_run_attempt"),
    )

def downgrade():
    op.drop_table("repair_attempts")
    op.drop_index("ix_repair_runs_project_created", table_name="repair_runs")
    op.drop_table("repair_runs")
