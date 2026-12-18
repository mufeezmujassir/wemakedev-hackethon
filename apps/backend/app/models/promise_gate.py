"""Auditable, deterministic Customer Promise Gate records."""
from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import JSON, ForeignKey, Index, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.entities import Base, TimestampMixin, UTCDateTime, utc_now


class PromiseGateEvaluation(TimestampMixin, Base):
    __tablename__ = "promise_gate_evaluations"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_promise_gate_evaluations_idempotency"),
        Index("ix_promise_gate_evaluations_project_created", "project_id", "created_at"),
        Index("ix_promise_gate_evaluations_ticket_created", "ticket_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    repository_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("project_repositories.id", ondelete="RESTRICT"), nullable=False)
    execution_profile_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("project_execution_profiles.id", ondelete="RESTRICT"), nullable=False)
    ticket_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("tickets.id", ondelete="RESTRICT"), nullable=False)
    job_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("agent_jobs.id", ondelete="RESTRICT"), nullable=False)
    investigation_run_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("agent_runs.id", ondelete="RESTRICT"), nullable=False)
    evaluation_type: Mapped[str] = mapped_column(String(24), nullable=False)
    candidate_reference: Mapped[str | None] = mapped_column(String(512))
    baseline_revision: Mapped[str | None] = mapped_column(String(120))
    baseline_source_tree_hash: Mapped[str | None] = mapped_column(String(64))
    candidate_revision: Mapped[str | None] = mapped_column(String(120))
    candidate_source_tree_hash: Mapped[str | None] = mapped_column(String(64))
    requirement_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    requirement_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False, default="04.1", server_default="04.1")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING", server_default="PENDING")
    decision: Mapped[str] = mapped_column(String(24), nullable=False, default="INCONCLUSIVE", server_default="INCONCLUSIVE")
    decision_summary: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    blocking_reasons: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    result: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    started_at: Mapped[object | None] = mapped_column(UTCDateTime())
    completed_at: Mapped[object | None] = mapped_column(UTCDateTime())

    checks: Mapped[list[PromiseGateRequirementCheck]] = relationship(back_populates="evaluation", cascade="all, delete-orphan")


class PromiseGateRequirementCheck(TimestampMixin, Base):
    __tablename__ = "promise_gate_requirement_checks"
    __table_args__ = (Index("ix_promise_gate_checks_evaluation", "evaluation_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    evaluation_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("promise_gate_evaluations.id", ondelete="RESTRICT"), nullable=False)
    requirement_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("requirements.id", ondelete="RESTRICT"))
    requirement_version_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("requirements.id", ondelete="RESTRICT"))
    customer_tenant_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"))
    test_definition_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("test_cases.id", ondelete="RESTRICT"))
    check_type: Mapped[str] = mapped_column(String(64), nullable=False)
    check_status: Mapped[str] = mapped_column(String(32), nullable=False)
    baseline_result: Mapped[dict | None] = mapped_column(JSON)
    candidate_result: Mapped[dict | None] = mapped_column(JSON)
    evidence_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    expected_behavior: Mapped[str | None] = mapped_column(Text)
    observed_behavior: Mapped[str | None] = mapped_column(Text)
    blocking: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="1")
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    checked_at: Mapped[object] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)

    evaluation: Mapped[PromiseGateEvaluation] = relationship(back_populates="checks")
