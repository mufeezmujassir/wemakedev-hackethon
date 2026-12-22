"""Lease-fenced creation and immutable lifecycle boundaries for repair runs."""
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models import (
    AgentJob,
    AgentRun,
    ProjectRepository,
    PromiseGateEvaluation,
    RepairAttempt,
    RepairRun,
)


def create_repair(db: Session, run_id: UUID, gate_id: UUID, scope: dict) -> RepairRun:
    run = db.get(AgentRun, run_id)
    gate = db.get(PromiseGateEvaluation, gate_id)
    if run is None or gate is None or gate.investigation_run_id != run.id or gate.decision != "PASSED" or gate.evaluation_type != "PRE_REPAIR":
        raise DomainError("INVALID_STATE", "A passed pre-repair authorization is required", 409)
    if gate.result.get("authorized_scope") != scope:
        raise DomainError("INVALID_STATE", "Scope differs from approved repair", 409)
    job = db.get(AgentJob, run.job_id)
    if job is None or run.source_revision is None or run.source_tree_hash is None:
        raise DomainError("INVALID_STATE", "Verified baseline identity is required", 409)
    active = db.scalar(select(RepairRun).where(RepairRun.job_id == job.id, RepairRun.status.in_(("PENDING", "AUTHORIZED", "PREPARING_WORKSPACE", "REPAIRING", "TESTING", "QUALITY_CHECK", "GATE_EVALUATION", "READY_FOR_PR"))))
    if active:
        return active
    repair = RepairRun(organization_id=run.organization_id, project_id=run.project_id, repository_id=run.repository_id, execution_profile_id=run.execution_profile_id, investigation_run_id=run.id, pre_repair_gate_id=gate.id, job_id=job.id, status="AUTHORIZED", baseline_revision=run.source_revision, baseline_source_tree_hash=run.source_tree_hash, requirement_snapshot_hash=gate.requirement_snapshot_hash, repair_scope=scope, started_at=datetime.now(UTC))
    job.ticket.status = "REPAIRING"
    db.add(repair)
    db.commit()
    db.refresh(repair)
    return repair


def finalize_repair(db: Session, repair_id: UUID, candidate: dict, gate) -> RepairRun:
    repair = db.get(RepairRun, repair_id)
    if repair is None:
        raise DomainError("NOT_FOUND", "Repair run not found", 404)
    repair.candidate_revision = candidate.get("candidate_revision")
    repair.candidate_source_tree_hash = candidate.get("candidate_source_tree_hash")
    repair.post_repair_gate_id = gate.id
    repair.status = "READY_FOR_PR" if gate.decision == "PASSED" else "REJECTED"
    job = db.get(AgentJob, repair.job_id)
    job.ticket.status = "AWAITING_REVIEW" if gate.decision == "PASSED" else "ESCALATED"
    repair.final_outcome = "CANDIDATE_PASSED" if gate.decision == "PASSED" else "CANDIDATE_REJECTED"
    repair.finished_at = datetime.now(UTC)
    db.commit()
    db.refresh(repair)
    return repair


def record_pull_request(db: Session, repair_id: UUID, data) -> RepairRun:
    repair = db.get(RepairRun, repair_id)
    if repair is None:
        raise DomainError("NOT_FOUND", "Repair run not found", 404)
    if repair.status != "READY_FOR_PR" or not repair.post_repair_gate_id:
        raise DomainError("INVALID_STATE", "A passed candidate gate is required", 409)
    if repair.candidate_revision != data.candidate_revision:
        raise DomainError("CONFLICT", "Pull request candidate does not match repair candidate", 409)
    repository = db.get(ProjectRepository, repair.repository_id)
    gate = db.get(PromiseGateEvaluation, repair.post_repair_gate_id)
    if (not repository or repository.provider != "GITHUB" or not repository.repository_url
            or data.url != f"{repository.repository_url}/pull/{data.number}"
            or data.branch != f"codex/repair-{repair.id}"
            or not gate or gate.decision != "PASSED" or gate.evaluation_type != "POST_REPAIR"
            or gate.investigation_run_id != repair.investigation_run_id
            or gate.candidate_revision != data.candidate_revision):
        raise DomainError("CONFLICT", "PR must match the approved repository, branch and gate", 409)
    if repair.workspace_reference and repair.workspace_reference.startswith("pr:"):
        if repair.workspace_reference != f"pr:{data.number}:{data.url}":
            raise DomainError("CONFLICT", "A different PR was already recorded", 409)
        return repair
    repair.candidate_branch = data.branch
    repair.workspace_reference = f"pr:{data.number}:{data.url}"
    repair.final_outcome = "PR_CREATED"
    repair.status = "READY_FOR_PR"
    db.commit()
    db.refresh(repair)
    return repair


def record_attempt(db: Session, repair_id: UUID, data) -> RepairAttempt:
    repair = db.get(RepairRun, repair_id)
    if repair is None:
        raise DomainError("NOT_FOUND", "Repair run not found", 404)
    from app.services.agent_runs import leased
    leased(db, repair.job_id, data, lock=True)
    existing = db.scalar(select(RepairAttempt).where(RepairAttempt.repair_run_id == repair.id, RepairAttempt.attempt_number == data.attempt_number))
    fields = data.model_dump(exclude={"worker_id", "lease_token"})
    if existing:
        if existing.prompt_hash == data.prompt_hash:
            return existing
        raise DomainError("CONFLICT", "Repair attempt identity already used", 409)
    attempt = RepairAttempt(repair_run_id=repair.id, **fields)
    repair.repair_attempt = max(repair.repair_attempt, data.attempt_number)
    repair.status = "REPAIRING" if data.status in ("STARTED", "RUNNING") else data.status
    job = db.get(AgentJob, repair.job_id)
    if data.status == "TESTING":
        job.ticket.status = "VERIFYING"
    if data.status in {"FAILED", "REJECTED"}:
        job.ticket.status = "ESCALATED"
        repair.finished_at = datetime.now(UTC)
        repair.final_outcome = data.error_code or data.status
    repair.candidate_revision = data.candidate_revision or repair.candidate_revision
    repair.candidate_source_tree_hash = data.candidate_source_tree_hash or repair.candidate_source_tree_hash
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return attempt
