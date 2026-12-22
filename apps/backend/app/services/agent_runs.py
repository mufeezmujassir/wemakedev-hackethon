"""Lease-fenced, atomic execution writes; evidence can only be appended."""
import hashlib
import json

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models import (
    AgentExecutionStep,
    AgentJob,
    AgentRun,
    AuditEvent,
    InvestigationEvidence,
    TicketMessage,
)
from app.repositories.agent_runs import context, latest
from app.services.workflows import audit, now

TERMINAL = {"COMPLETED", "FAILED", "INTERRUPTED", "CANCELLED"}


def leased(db: Session, job_id, data, *, lock=False):
    instant = now()
    predicate = (AgentJob.id == job_id, AgentJob.lease_token == data.lease_token,
                 AgentJob.worker_id == data.worker_id, AgentJob.status.in_(("CLAIMED", "RUNNING")),
                 AgentJob.lease_expires_at > instant)
    if lock:
        # Serialize writes through the job row before checking child state. A claim
        # cannot replace the lease between this fence and transaction commit.
        if db.execute(update(AgentJob).where(*predicate).values(heartbeat_at=AgentJob.heartbeat_at)).rowcount != 1:
            db.rollback()
            raise DomainError("STALE_LEASE", "Current valid worker lease required", 409)
    else:
        if db.scalar(select(AgentJob.id).where(*predicate)) is None:
            raise DomainError("STALE_LEASE", "Current valid worker lease required", 409)
    return db.get(AgentJob, job_id)


def run_for_write(db, run_id, data):
    run = db.get(AgentRun, run_id)
    if run is None:
        raise DomainError("NOT_FOUND", "Run not found", 404)
    leased(db, run.job_id, data, lock=True)
    if run.lease_token != data.lease_token or run.worker_id != data.worker_id:
        raise DomainError("STALE_LEASE", "Run belongs to another lease", 409)
    return run


def start(db, job_id, data):
    job = leased(db, job_id, data, lock=True)
    previous = latest(db, job.id)
    if previous and previous.lease_token == data.lease_token and previous.worker_id == data.worker_id:
        db.commit()
        return previous
    if previous and previous.status in ("PENDING", "RUNNING", "INTERRUPTED", "COMPLETED"):
        # Reclaim even a completed run: a crash between run finalization and job
        # completion must reconcile the same run, not create a second logical run.
        previous.worker_id = data.worker_id
        previous.lease_token = data.lease_token
        previous.recovery_count += 1
        if previous.status == "INTERRUPTED":
            previous.error_code = None
            previous.status = "RUNNING"
            previous.current_stage = "CONTEXT_LOADING" if previous.current_stage == "FINISHED" else previous.current_stage
            previous.finished_at = None
        db.commit()
        return previous
    run = AgentRun(job_id=job.id, run_number=job.attempt_count,
                   worker_id=data.worker_id, lease_token=data.lease_token,
                   input_snapshot=context(db, job), provider=data.provider,
                   model=data.model, source_revision=data.source_revision,
                   source_tree_hash=data.source_tree_hash, organization_id=job.organization_id,
                   project_id=job.project_id, repository_id=job.repository_id,
                   execution_profile_id=job.execution_profile_id)
    db.add(run)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise DomainError("CONFLICT", "Run identity already exists", 409) from None
    return run


def change_run(db, run_id, data):
    run = run_for_write(db, run_id, data)
    changes = data.model_dump(exclude_unset=True, exclude={"worker_id", "lease_token"})
    summary = changes.pop("result_summary", None)
    outcome = changes.pop("outcome", None)
    question = changes.pop("clarification_question", None)
    if any(v is not None for v in (summary, outcome, question)):
        if "result" in changes:
            raise DomainError("INVALID_PAYLOAD", "Choose result or result_summary/outcome", 400)
        if isinstance(summary, dict):
            changes["result"] = dict(summary)
            if outcome is not None:
                changes["result"]["outcome"] = outcome
            if question is not None:
                changes["result"]["clarification_question"] = question
        else:
            changes["result"] = {"summary": summary, "outcome": outcome, "clarification_question": question}
    if run.status in TERMINAL:
        if all(getattr(run, key) == value for key, value in changes.items()):
            db.commit()
            return run
        raise DomainError("INVALID_STATE", "Final run cannot change", 409)
    if changes.get("status") == "PENDING" and run.status != "PENDING":
        raise DomainError("INVALID_STATE", "Run cannot restart", 409)
    if changes.get("status") in TERMINAL:
        if changes.get("current_stage", run.current_stage) != "FINISHED":
            raise DomainError("INVALID_STATE", "Final run must have FINISHED stage", 409)
        changes["finished_at"] = now()
    elif changes.get("current_stage") == "FINISHED":
        raise DomainError("INVALID_STATE", "FINISHED requires terminal status", 409)
    ticket = run.job.ticket
    if changes.get("status") == "RUNNING" and ticket.status == "RECEIVED":
        ticket.status = "TRIAGING"
    if changes.get("current_stage") == "INVESTIGATION" and ticket.status == "TRIAGING":
        ticket.status = "INVESTIGATING"
    if changes.get("status") == "COMPLETED" and ticket.status in ("TRIAGING", "INVESTIGATING"):
        result = changes.get("result") or {}
        classification = (result.get("triage") or {}).get("classification")
        if classification in {"FEATURE_REQUEST", "SUSPECTED_BUG", "REQUIREMENT_CONFLICT", "INSUFFICIENT_INFORMATION",
                              "USAGE_QUESTION", "CONFIGURATION_ISSUE", "DUPLICATE"}:
            ticket.classification = classification
        if result.get("outcome") in {"FEATURE_NOT_AUTHORIZED", "REQUIREMENT_CHANGE_BLOCKED", "REQUIREMENT_NOT_DEFINED", "ESCALATED"}:
            ticket.status = "ESCALATED"
    if changes.get("status") == "RUNNING" and run.started_at is None:
        changes["started_at"] = now()
    if changes.get("status") == "COMPLETED" and (changes.get("result") or {}).get("outcome") == "AWAITING_CLARIFICATION":
        _request_clarification(db, run, changes["result"])
    for key, value in changes.items():
        setattr(run, key, value)
    db.commit()
    return run


def _request_clarification(db, run, result):
    question = result.get("clarification_question")
    if not question and isinstance(result.get("triage"), dict):
        questions = result["triage"].get("clarification_questions")
        if isinstance(questions, list) and questions:
            question = questions[0]
    if not isinstance(question, str) or not question.strip() or len(question) > 2000:
        raise DomainError("INVALID_PAYLOAD", "Clarification question required", 400)
    ticket = run.job.ticket
    if ticket.status == "RECEIVED":
        ticket.status = "TRIAGING"
        db.flush()
    if ticket.status in ("TRIAGING", "INVESTIGATING"):
        ticket.status = "AWAITING_INFORMATION"
    elif ticket.status != "AWAITING_INFORMATION":
        raise DomainError("INVALID_TRANSITION", "Ticket cannot await clarification", 409)
    event_key = f"run:{run.id}:clarification"
    if db.scalar(select(AuditEvent).where(AuditEvent.source_event_id == event_key)):
        return
    message = TicketMessage(ticket_id=ticket.id, author_type="AGENT", author_agent="Omega",
                            message=question.strip(), visibility="PUBLIC", message_type="CLARIFICATION_REQUEST",
                            metadata_json={"source_run_id": str(run.id)})
    db.add(message)
    db.flush()
    audit(db, "CLARIFICATION_REQUESTED", message, tenant_id=ticket.tenant_id,
          ticket_id=ticket.id, job_id=run.job_id, source_event_id=event_key)


def add_step(db, run_id, data):
    run = run_for_write(db, run_id, data)
    if run.status in TERMINAL:
        raise DomainError("INVALID_STATE", "Final run is immutable", 409)
    if run.recovery_count and data.status == "RUNNING":
        unfinished = db.scalar(select(AgentExecutionStep).where(
            AgentExecutionStep.run_id == run.id, AgentExecutionStep.step_key == data.step_key,
            AgentExecutionStep.agent_name == data.agent_name, AgentExecutionStep.status == "RUNNING",
        ))
        if unfinished:
            db.commit()
            return unfinished
    existing = db.scalar(select(AgentExecutionStep).where(AgentExecutionStep.run_id == run.id,
        AgentExecutionStep.step_key == data.step_key, AgentExecutionStep.attempt_number == data.attempt_number))
    fields = data.model_dump(exclude={"worker_id", "lease_token"})
    if existing:
        if all(getattr(existing, k) == v for k, v in fields.items()) or (
            run.recovery_count > 0 and existing.status == "RUNNING" and data.status == "RUNNING"
            and existing.step_key == data.step_key and existing.agent_name == data.agent_name
        ):
            db.commit()
            return existing
        raise DomainError("CONFLICT", "Step identity already used", 409)
    step = AgentExecutionStep(run_id=run.id, **fields,
                              started_at=now() if data.status == "RUNNING" else None,
                              finished_at=now() if data.status in TERMINAL else None)
    db.add(step)
    run.total_steps += 1
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise DomainError("CONFLICT", "Step identity already exists", 409) from None
    return step


def change_step(db, step_id, data):
    step = db.get(AgentExecutionStep, step_id)
    if step is None:
        raise DomainError("NOT_FOUND", "Step not found", 404)
    run = run_for_write(db, step.run_id, data)
    changes = data.model_dump(exclude_unset=True, exclude={"worker_id", "lease_token"})
    if step.status in TERMINAL:
        if all(getattr(step, k) == v for k, v in changes.items()):
            db.commit()
            return step
        raise DomainError("INVALID_STATE", "Final step cannot change", 409)
    if run.status in TERMINAL:
        raise DomainError("INVALID_STATE", "Final run is immutable", 409)
    if changes.get("status") == "PENDING" and step.status != "PENDING":
        raise DomainError("INVALID_STATE", "Step cannot restart", 409)
    if changes.get("status") == "RUNNING" and step.started_at is None:
        changes["started_at"] = now()
    if changes.get("status") in TERMINAL:
        changes["finished_at"] = now()
    for key, value in changes.items():
        setattr(step, key, value)
    db.commit()
    return step


def add_evidence(db, run_id, data):
    run = run_for_write(db, run_id, data)
    fields = data.model_dump(exclude={"worker_id", "lease_token"})
    supplied_digest = fields.pop("content_sha256")
    digest = supplied_digest or hashlib.sha256(json.dumps(fields, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    existing = db.scalar(select(InvestigationEvidence).where(
        InvestigationEvidence.run_id == run_id, InvestigationEvidence.evidence_key == data.evidence_key))
    if existing:
        if existing.content_sha256 == digest and all(getattr(existing, k) == v for k, v in fields.items()):
            db.commit()
            return existing
        raise DomainError("CONFLICT", "Evidence identity already used", 409)
    if run.status in TERMINAL:
        raise DomainError("INVALID_STATE", "Final run is immutable", 409)
    if data.step_id:
        step = db.get(AgentExecutionStep, data.step_id)
        if step is None or step.run_id != run.id:
            raise DomainError("INVALID_RELATIONSHIP", "Step is not in this run", 409)
    requirement_ids = {r["id"] for r in run.input_snapshot["requirements"]}
    test_ids = {t["id"]: t["requirement_id"] for t in run.input_snapshot["test_cases"]}
    if data.requirement_id and str(data.requirement_id) not in requirement_ids:
        raise DomainError("INVALID_RELATIONSHIP", "Requirement not in run context", 409)
    if data.test_case_id and (str(data.test_case_id) not in test_ids or
                              (data.requirement_id and test_ids[str(data.test_case_id)] != str(data.requirement_id))):
        raise DomainError("INVALID_RELATIONSHIP", "Test case not in run context", 409)
    evidence = InvestigationEvidence(run_id=run.id, content_sha256=digest, **fields)
    db.add(evidence)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise DomainError("CONFLICT", "Evidence identity already exists", 409) from None
    return evidence
