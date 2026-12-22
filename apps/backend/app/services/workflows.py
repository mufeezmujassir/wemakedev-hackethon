"""Transactional business operations; handlers never commit partial workflows."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import and_, or_, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.models import (
    AgentExecutionStep,
    AgentJob,
    AgentRun,
    AuditEvent,
    Requirement,
    TestCase,
    Ticket,
    TicketMessage,
)
from app.repositories import work_items
from app.services.commercial import resolve_ticket_project


def now():
    return datetime.now(UTC)


def audit(db: Session, action: str, entity, *, actor=None, tenant_id=None, ticket_id=None, job_id=None, details=None, source_event_id=None):
    event = AuditEvent(action=action, entity_type=type(entity).__name__.upper(), entity_id=entity.id,
                       actor_type="USER" if actor else "SYSTEM", actor_user_id=actor.id if actor else None,
                       tenant_id=tenant_id, ticket_id=ticket_id, job_id=job_id, details=details or {},
                       source_event_id=source_event_id)
    db.add(event)
    return event


def create_ticket(db: Session, data, user):
    from app.models import Tenant
    tenant_id = user.tenant_id if user.role == "CUSTOMER" else data.tenant_id
    if user.role == "CUSTOMER" and data.tenant_id not in (None, user.tenant_id):
        raise DomainError("FORBIDDEN", "Tenant identity cannot be changed", 403)
    tenant = db.get(Tenant, tenant_id) if tenant_id else None
    if tenant is None or tenant.status != "ACTIVE":
        raise DomainError("TENANT_UNAVAILABLE", "Active tenant required", 400)
    project_context = resolve_ticket_project(db, tenant_id, data.project_id, user) if data.project_id is not None or user.role == "CUSTOMER" else None
    project = repository = profile = None
    if project_context:
        project, repository, profile = project_context
    try:
        ticket = Ticket(ticket_number=f"PG-{uuid4().hex.upper()}", tenant_id=tenant.id,
                        organization_id=project.organization_id if project else None,
                        project_id=project.id if project else None, created_by=user.id,
                        source="CUSTOMER_PORTAL" if user.role == "CUSTOMER" else "ADMIN_PORTAL",
                        title=data.title, description=data.description, affected_module=data.affected_module,
                        expected_behavior=data.expected_behavior, actual_behavior=data.actual_behavior,
                        reproduction_steps=data.reproduction_steps)
        db.add(ticket)
        db.flush()
        job = AgentJob(ticket_id=ticket.id, organization_id=project.organization_id if project else None,
                       project_id=project.id if project else None,
                       repository_id=repository.id if repository else None,
                       execution_profile_id=profile.id if profile else None,
                       job_type="TICKET_INVESTIGATION", idempotency_key=f"ticket:{ticket.id}:investigation",
                       max_attempts=get_settings().max_repair_attempts, scheduled_at=now())
        db.add(job)
        db.flush()
        audit(db, "TICKET_CREATED", ticket, actor=user, tenant_id=tenant.id, ticket_id=ticket.id)
        audit(db, "JOB_CREATED", job, tenant_id=tenant.id, ticket_id=ticket.id, job_id=job.id)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(ticket)
    return ticket


TRANSITIONS = {
    "RECEIVED": {"TRIAGING", "ESCALATED", "CLOSED"},
    "TRIAGING": {"INVESTIGATING", "AWAITING_INFORMATION", "ESCALATED", "CLOSED"},
    "INVESTIGATING": {"AWAITING_INFORMATION", "REPRODUCED", "ESCALATED", "CLOSED"},
    "AWAITING_INFORMATION": {"TRIAGING", "INVESTIGATING", "CLOSED"},
    "REPRODUCED": {"REPAIRING", "ESCALATED"},
    "REPAIRING": {"VERIFYING", "ESCALATED"},
    "VERIFYING": {"AWAITING_REVIEW", "REPAIRING", "ESCALATED"},
    "AWAITING_REVIEW": {"DEPLOYED", "ESCALATED"},
    "DEPLOYED": {"RESOLVED", "ESCALATED"},
    "RESOLVED": {"CLOSED", "ESCALATED"},
    "ESCALATED": {"TRIAGING", "CLOSED"},
    "CLOSED": set(),
}


def update_ticket(db, ticket, data, user):
    changes = data.model_dump(exclude_unset=True)
    if user.role == "CUSTOMER" and set(changes) - {"title", "description"}:
        raise DomainError("FORBIDDEN", "Internal fields require staff", 403)
    if "status" in changes and changes["status"] not in TRANSITIONS.get(ticket.status, set()):
        raise DomainError("INVALID_TRANSITION", "Invalid ticket transition", 409)
    if changes.get("classification") == "CONFIRMED_BUG":
        raise DomainError("EVIDENCE_REQUIRED", "Reproduction evidence is required", 409)
    if changes.get("assigned_to"):
        from app.models import User
        assignee = db.get(User, changes["assigned_to"])
        if assignee is None or assignee.role not in ("QA_ENGINEER", "ADMIN") or assignee.status != "ACTIVE":
            raise DomainError("INVALID_ASSIGNEE", "Active platform staff assignee required", 400)
    for key, value in changes.items():
        setattr(ticket, key, value)
    audit(db, "TICKET_UPDATED", ticket, actor=user, tenant_id=ticket.tenant_id, ticket_id=ticket.id,
          details={"fields": list(changes)})
    db.commit()
    return ticket


def add_message(db, ticket, data, user):
    if user.role == "CUSTOMER" and (data.visibility != "PUBLIC" or data.message_type == "INTERNAL_NOTE"):
        raise DomainError("FORBIDDEN", "Internal messages require staff", 403)
    message = TicketMessage(ticket_id=ticket.id, author_user_id=user.id,
                            author_type="CUSTOMER" if user.role == "CUSTOMER" else "STAFF",
                            message=data.message, visibility=data.visibility, message_type=data.message_type,
                            metadata_json={})
    db.add(message)
    db.flush()
    audit(db, "TICKET_MESSAGE_ADDED", message, actor=user, tenant_id=ticket.tenant_id, ticket_id=ticket.id)
    db.commit()
    return message


def propose_requirement(db, data, user, *, previous=None):
    if data.source_ticket_id:
        ticket = db.get(Ticket, data.source_ticket_id)
        if ticket is None or ticket.tenant_id != data.tenant_id:
            raise DomainError("INVALID_SOURCE", "Source ticket not found in requirement tenant", 404)
    if previous is None and work_items.requirement_by_key(db, data.requirement_key):
        raise DomainError("CONFLICT", "Requirement key already exists", 409)
    if data.project_id:
        from app.services.commercial import project_access
        project = project_access(db, data.project_id, user)
        if data.organization_id and data.organization_id != project.organization_id:
            raise DomainError("INVALID_SCOPE", "Project ownership mismatch", 400)
        data.organization_id = project.organization_id
    if previous and (data.project_id != previous.project_id or data.organization_id != previous.organization_id or data.requirement_key != previous.requirement_key or data.tenant_id != previous.tenant_id or data.scope != previous.scope):
        raise DomainError("INVALID_VERSION", "Requirement identity cannot change", 409)
    version = work_items.latest_requirement_version(db, data.requirement_key) + 1
    item = Requirement(**data.model_dump(), created_by=user.id, version=version,
                       supersedes_id=previous.id if previous else None, status="PROPOSED")
    db.add(item)
    db.flush()
    audit(db, "REQUIREMENT_PROPOSED", item, actor=user, tenant_id=item.tenant_id)
    db.commit()
    return item


def approve_requirement(db, item, user, notes):
    if item.status != "PROPOSED":
        raise DomainError("INVALID_STATE", "Only proposals can be approved", 409)
    active = work_items.active_requirement(db, item.requirement_key)
    if active:
        active.status = "SUPERSEDED"
        db.flush()  # release the partial unique ACTIVE key before activating the successor
        audit(db, "REQUIREMENT_SUPERSEDED", active, actor=user, tenant_id=active.tenant_id)
    item.status = "ACTIVE"
    item.approved_by = user.id
    item.approved_at = now()
    item.approval_notes = notes
    audit(db, "REQUIREMENT_APPROVED", item, actor=user, tenant_id=item.tenant_id)
    db.commit()
    return item


def propose_test(db, requirement, data, user, previous=None):
    if previous and data.test_case_key != previous.test_case_key:
        raise DomainError("INVALID_VERSION", "Test identity cannot change", 409)
    if not previous and work_items.test_key_exists(db, data.test_case_key):
        raise DomainError("CONFLICT", "Test identity exists", 409)
    version = work_items.latest_test_version(db, data.test_case_key) + 1
    item = TestCase(**(data.model_dump() | {"description": data.description or ""}), requirement_id=requirement.id, created_by=user.id,
                    version=version, supersedes_id=previous.id if previous else None, status="DRAFT")
    db.add(item)
    db.commit()
    return item


def claim_job(db, job_id, worker_id):
    instant = now()
    token = uuid4()
    eligible = and_(AgentJob.id == job_id, AgentJob.attempt_count < AgentJob.max_attempts,
                    or_(and_(AgentJob.status.in_(["PENDING", "RETRY_PENDING"]), AgentJob.scheduled_at <= instant),
                        and_(AgentJob.status.in_(["CLAIMED", "RUNNING"]), AgentJob.lease_expires_at < instant)))
    result = db.execute(update(AgentJob).where(eligible).values(
        status="CLAIMED", worker_id=worker_id, lease_token=token,
        lease_expires_at=instant + timedelta(seconds=get_settings().agent_job_lease_seconds),
        claimed_at=instant, heartbeat_at=instant, attempt_count=AgentJob.attempt_count + 1,
    ).returning(AgentJob.id))
    if result.scalar_one_or_none() is None:
        db.rollback()
        raise DomainError("JOB_UNAVAILABLE", "Job not eligible for claim", 409)
    job = db.get(AgentJob, job_id)
    audit(db, "JOB_CLAIMED" if job.attempt_count == 1 else "JOB_RECLAIMED", job,
          ticket_id=job.ticket_id, job_id=job.id)
    db.commit()
    return job


def valid_lease(db, job_id, token, *, completion=False):
    job = db.get(AgentJob, job_id)
    if job is None:
        raise DomainError("NOT_FOUND", "Job not found", 404)
    if completion and job.status == "COMPLETED" and job.lease_token == token:
        return job
    if job.status not in ("CLAIMED", "RUNNING") or job.lease_token != token or not job.lease_expires_at or job.lease_expires_at < now():
        raise DomainError("STALE_LEASE", "Current valid lease required", 409)
    return job


def update_job(db, job_id, data, action):
    job = valid_lease(db, job_id, data.lease_token, completion=action == "complete")
    if action == "complete" and job.status == "COMPLETED":
        return job
    instant = now()
    if action == "heartbeat":
        values = {"heartbeat_at": instant, "lease_expires_at": instant + timedelta(seconds=get_settings().agent_job_lease_seconds)}
        event = "JOB_HEARTBEAT"
    elif action == "progress":
        values = {"status": "RUNNING", "progress_percentage": data.progress_percentage,
                  "current_step": data.current_step, "checkpoint_reference": data.checkpoint_reference}
        event = "JOB_PROGRESS_UPDATED"
    elif action == "complete":
        values = {"status": "COMPLETED", "completed_at": instant, "error_code": None, "error_message": None, "result_payload": data.result_payload,
                  "omega_run_id": data.omega_run_id, "checkpoint_reference": data.checkpoint_reference}
        event = "JOB_COMPLETED"
    elif action == "defer":
        from datetime import datetime
        try:
            scheduled_at = datetime.fromisoformat(data.scheduled_at)
        except ValueError as exc:
            raise DomainError("INVALID_PAYLOAD", "Valid scheduled_at required", 400) from exc
        if scheduled_at <= instant:
            raise DomainError("INVALID_PAYLOAD", "Deferral must be in the future", 400)
        values = {"status": "RETRY_PENDING", "scheduled_at": scheduled_at, "error_code": data.error_code,
                  "error_message": data.error_message[:500], "lease_token": None, "worker_id": None,
                  "lease_expires_at": None, "heartbeat_at": None}
        event = "JOB_DEFERRED"
    else:
        values = {"status": "FAILED", "completed_at": instant, "error_code": data.error_code,
                  "error_message": data.error_message[:500]}
        event = "JOB_FAILED"
    result = db.execute(update(AgentJob).where(AgentJob.id == job_id,
        AgentJob.lease_token == data.lease_token, AgentJob.status.in_(["CLAIMED", "RUNNING"]),
        AgentJob.lease_expires_at >= instant).values(**values))
    if result.rowcount != 1:
        db.rollback()
        raise DomainError("STALE_LEASE", "Current valid lease required", 409)
    if action == "fail" and job.ticket.status in ("TRIAGING", "INVESTIGATING", "REPAIRING", "VERIFYING"):
        job.ticket.status = "ESCALATED"
    if action in {"fail", "defer"}:
        runs = db.query(AgentRun).filter(
            AgentRun.job_id == job_id, AgentRun.lease_token == data.lease_token,
            AgentRun.status.in_(("PENDING", "RUNNING")),
        ).all()
        for run in runs:
            run.status = "FAILED" if action == "fail" else "INTERRUPTED"
            run.finished_at = instant
            run.error_code = data.error_code
            if action == "fail":
                run.current_stage = "FINISHED"
            db.execute(update(AgentExecutionStep).where(
                AgentExecutionStep.run_id == run.id, AgentExecutionStep.status == "RUNNING"
            ).values(status=run.status, finished_at=instant))
    db.refresh(job)
    audit(db, event, job, ticket_id=job.ticket_id, job_id=job.id)
    db.commit()
    return job
