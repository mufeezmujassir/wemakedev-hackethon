"""Add durable agent run, step, and evidence entities.

Revision ID: 20260401_02
Revises: 20260401_01
"""
import sqlalchemy as sa
from alembic import op

revision = "20260401_02"
down_revision = "20260401_01"
branch_labels = None
depends_on = None


def _id(name, target=None, required=False):
    return sa.Column(name, sa.Uuid(as_uuid=True),
                     sa.ForeignKey(f"{target}.id", name=f"fk_{_TABLE}_{name}_{target}", ondelete="RESTRICT") if target else None,
                     nullable=not required)


def _time(name, required=False):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=not required,
                     server_default=sa.func.current_timestamp() if required else None)


def _enum(table, name, values, default):
    enum_name = {("agent_runs", "status"): "run_status", ("agent_runs", "current_stage"): "run_stage",
                 ("agent_execution_steps", "status"): "step_status"}[(table, name)]
    return (sa.Column(name, sa.Enum(*values, name=enum_name, native_enum=False,
                                    create_constraint=False, length=48), nullable=False, server_default=default),
            sa.CheckConstraint(f"{name} IN ({', '.join(repr(v) for v in values)})",
                               name=sa.schema.conv(f"ck_{table}_{enum_name}")))


def upgrade():
    global _TABLE
    _TABLE = "agent_runs"
    op.create_table("agent_runs",
        _id("id", required=True), _id("job_id", "agent_jobs", True),
        sa.Column("run_number", sa.Integer(), nullable=False),
        sa.Column("recovery_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_steps", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("worker_id", sa.String(150), nullable=False), _id("lease_token", required=True),
        *_enum("agent_runs", "status", ("PENDING", "RUNNING", "COMPLETED", "FAILED", "INTERRUPTED", "CANCELLED"), "PENDING"),
        *_enum("agent_runs", "current_stage", ("CONTEXT_LOADING", "TRIAGE", "INVESTIGATION", "VERIFICATION", "FINALIZING", "FINISHED"), "CONTEXT_LOADING"),
        sa.Column("input_snapshot", sa.JSON(none_as_null=True), nullable=False),
        sa.Column("result", sa.JSON(none_as_null=True)),
        sa.Column("source_revision", sa.String(120)), sa.Column("provider", sa.String(120)), sa.Column("model", sa.String(120)),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        _time("started_at"), _time("finished_at"),
        sa.Column("error_code", sa.String(100)), sa.Column("error_message", sa.String(500)),
        _time("created_at", True), _time("updated_at", True),
        sa.PrimaryKeyConstraint("id", name="pk_agent_runs"),
        sa.UniqueConstraint("job_id", "run_number", name="uq_agent_runs_job_id_run_number"),
        sa.CheckConstraint("run_number > 0 AND recovery_count >= 0 AND total_steps >= 0 AND input_tokens >= 0 AND output_tokens >= 0", name="ck_agent_runs_valid_counters"))
    op.create_index("ix_agent_runs_job_active", "agent_runs", ["job_id"], unique=True,
                    sqlite_where=sa.text("status IN ('PENDING', 'RUNNING')"),
                    postgresql_where=sa.text("status IN ('PENDING', 'RUNNING')"))
    _TABLE = "agent_execution_steps"
    op.create_table("agent_execution_steps",
        _id("id", required=True), _id("run_id", "agent_runs", True),
        sa.Column("step_key", sa.String(150), nullable=False), sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False), sa.Column("agent_name", sa.String(150), nullable=False),
        sa.Column("step_type", sa.String(100), nullable=False),
        *_enum("agent_execution_steps", "status", ("PENDING", "RUNNING", "COMPLETED", "FAILED", "INTERRUPTED", "CANCELLED"), "PENDING"),
        sa.Column("input_summary", sa.JSON(none_as_null=True)), sa.Column("output_summary", sa.JSON(none_as_null=True)),
        sa.Column("validation_errors", sa.JSON(none_as_null=True)),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("summary", sa.String(2000)), sa.Column("validation", sa.JSON(none_as_null=True)),
        sa.Column("checkpoint_reference", sa.String(512)),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        _time("started_at"), _time("finished_at"), _time("created_at", True), _time("updated_at", True),
        sa.PrimaryKeyConstraint("id", name="pk_agent_execution_steps"),
        sa.UniqueConstraint("run_id", "step_key", "attempt_number", name="uq_agent_execution_steps_run_id_step_key_attempt_number"),
        sa.CheckConstraint("attempt_number > 0 AND sequence_number > 0 AND duration_ms >= 0 AND input_tokens >= 0 AND output_tokens >= 0", name="ck_agent_execution_steps_valid_counters"))
    op.create_index("ix_agent_execution_steps_run_sequence", "agent_execution_steps", ["run_id", "sequence_number"])
    _TABLE = "investigation_evidence"
    op.create_table("investigation_evidence",
        _id("id", required=True), _id("run_id", "agent_runs", True),
        _id("step_id", "agent_execution_steps"), _id("requirement_id", "requirements"), _id("test_case_id", "test_cases"),
        sa.Column("evidence_key", sa.String(150), nullable=False),
        sa.Column("evidence_type", sa.String(100), nullable=False),
        sa.Column("title", sa.String(250)),
        sa.Column("summary", sa.String(2000), nullable=False),
        sa.Column("tool_name", sa.String(150)), sa.Column("tool_arguments", sa.JSON(none_as_null=True)),
        sa.Column("stdout", sa.String(4000)), sa.Column("stderr", sa.String(4000)),
        sa.Column("source_revision", sa.String(120)), sa.Column("source_reference", sa.String(512)),
        sa.Column("actual_result", sa.JSON(none_as_null=True)),
        sa.Column("content", sa.JSON(none_as_null=True)),
        sa.Column("exit_code", sa.Integer()), sa.Column("duration_ms", sa.Integer()),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("metadata_json", sa.JSON(none_as_null=True), nullable=False),
        _time("collected_at", True), _time("created_at", True),
        sa.CheckConstraint("duration_ms IS NULL OR duration_ms >= 0", name="ck_investigation_evidence_valid_duration"),
        sa.PrimaryKeyConstraint("id", name="pk_investigation_evidence"),
        sa.UniqueConstraint("run_id", "evidence_key", name="uq_investigation_evidence_run_id_evidence_key"))
    op.create_index("ix_investigation_evidence_run_created", "investigation_evidence", ["run_id", "created_at"])


def downgrade():
    op.drop_index("ix_investigation_evidence_run_created", table_name="investigation_evidence")
    op.drop_table("investigation_evidence")
    op.drop_index("ix_agent_execution_steps_run_sequence", table_name="agent_execution_steps")
    op.drop_table("agent_execution_steps")
    op.drop_index("ix_agent_runs_job_active", table_name="agent_runs")
    op.drop_table("agent_runs")
