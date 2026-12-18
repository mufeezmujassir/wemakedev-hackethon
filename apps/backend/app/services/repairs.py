"""Lease-fenced creation and immutable lifecycle boundaries for repair runs."""
from datetime import UTC, datetime
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.exceptions import DomainError
from app.models import AgentJob, AgentRun, PromiseGateEvaluation, RepairRun

def create_repair(db: Session, run_id: UUID, gate_id: UUID, scope: dict) -> RepairRun:
    run = db.get(AgentRun, run_id)
    gate = db.get(PromiseGateEvaluation, gate_id)
    if run is None or gate is None or gate.investigation_run_id != run.id or gate.decision != "PASSED" or gate.evaluation_type != "PRE_REPAIR":
        raise DomainError("INVALID_STATE", "A passed pre-repair authorization is required", 409)
    job = db.get(AgentJob, run.job_id)
    if job is None or run.source_revision is None or run.source_tree_hash is None:
        raise DomainError("INVALID_STATE", "Verified baseline identity is required", 409)
    active = db.scalar(select(RepairRun).where(RepairRun.job_id == job.id, RepairRun.status.in_(("PENDING", "AUTHORIZED", "PREPARING_WORKSPACE", "REPAIRING", "TESTING", "QUALITY_CHECK", "GATE_EVALUATION", "READY_FOR_PR"))))
    if active:
        return active
    repair = RepairRun(organization_id=run.organization_id, project_id=run.project_id, repository_id=run.repository_id, execution_profile_id=run.execution_profile_id, investigation_run_id=run.id, pre_repair_gate_id=gate.id, job_id=job.id, status="AUTHORIZED", baseline_revision=run.source_revision, baseline_source_tree_hash=run.source_tree_hash, requirement_snapshot_hash=gate.requirement_snapshot_hash, repair_scope=scope, started_at=datetime.now(UTC))
    db.add(repair)
    db.commit()
    db.refresh(repair)
    return repair
