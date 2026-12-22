"""Durable, append-only records for authorized repair attempts."""
from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import JSON, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.entities import Base, TimestampMixin, UTCDateTime


class RepairRun(TimestampMixin, Base):
    __tablename__ = "repair_runs"
    __table_args__ = (Index("ix_repair_runs_project_created", "project_id", "created_at"),)
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    repository_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("project_repositories.id", ondelete="RESTRICT"), nullable=False)
    execution_profile_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("project_execution_profiles.id", ondelete="RESTRICT"), nullable=False)
    investigation_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("agent_runs.id", ondelete="RESTRICT"), nullable=False)
    pre_repair_gate_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("promise_gate_evaluations.id", ondelete="RESTRICT"), nullable=False)
    job_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("agent_jobs.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", server_default="PENDING")
    repair_attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    baseline_revision: Mapped[str] = mapped_column(String(120), nullable=False)
    baseline_source_tree_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    requirement_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    workspace_reference: Mapped[str | None] = mapped_column(String(1000))
    candidate_branch: Mapped[str | None] = mapped_column(String(255))
    candidate_revision: Mapped[str | None] = mapped_column(String(120))
    candidate_source_tree_hash: Mapped[str | None] = mapped_column(String(64))
    coding_agent: Mapped[str | None] = mapped_column(String(120))
    coding_agent_version: Mapped[str | None] = mapped_column(String(120))
    post_repair_gate_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("promise_gate_evaluations.id", ondelete="RESTRICT"))
    final_outcome: Mapped[str | None] = mapped_column(String(64))
    error_code: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(String(500))
    repair_scope: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    started_at: Mapped[object | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[object | None] = mapped_column(UTCDateTime())
    attempts: Mapped[list[RepairAttempt]] = relationship(back_populates="repair_run", cascade="all, delete-orphan")

class RepairAttempt(TimestampMixin, Base):
    __tablename__ = "repair_attempts"
    __table_args__ = (Index("ix_repair_attempts_run_attempt", "repair_run_id", "attempt_number", unique=True),)
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    repair_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("repair_runs.id", ondelete="RESTRICT"), nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", server_default="PENDING")
    prompt_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    coding_agent_exit_code: Mapped[int | None] = mapped_column(Integer)
    sanitized_stdout: Mapped[str | None] = mapped_column(Text)
    sanitized_stderr: Mapped[str | None] = mapped_column(Text)
    execution_duration_ms: Mapped[int | None] = mapped_column(Integer)
    changed_file_summary: Mapped[dict | None] = mapped_column(JSON)
    candidate_revision: Mapped[str | None] = mapped_column(String(120))
    candidate_source_tree_hash: Mapped[str | None] = mapped_column(String(64))
    test_evidence_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    promise_gate_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("promise_gate_evaluations.id", ondelete="RESTRICT"))
    error_code: Mapped[str | None] = mapped_column(String(100))
    started_at: Mapped[object | None] = mapped_column(UTCDateTime())
    completed_at: Mapped[object | None] = mapped_column(UTCDateTime())
    repair_run: Mapped[RepairRun] = relationship(back_populates="attempts")
