from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.common import listing, ok, page_params, serialize
from app.api.dependencies import worker
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.models import AgentJob, AuditEvent
from app.schemas.requests import (
    Claim,
    Completion,
    Deferral,
    Failure,
    Lease,
    Progress,
    WorkerEvent,
)
from app.services.workflows import audit, claim_job, now, update_job, valid_lease

router = APIRouter(prefix="/internal/jobs", tags=["internal"], dependencies=[Depends(worker)])


@router.get("/pending")
def pending(submitted_only: bool = False, job_id: UUID | None = None, project_id: UUID | None = None, p: tuple = Depends(page_params), db: Session = Depends(get_db)):
    instant = now()
    stmt = select(AgentJob).where(AgentJob.attempt_count < AgentJob.max_attempts,
        or_(AgentJob.status.in_(["PENDING", "RETRY_PENDING"]),
            (AgentJob.status.in_(["CLAIMED", "RUNNING"])) & (AgentJob.lease_expires_at < instant)),
        AgentJob.scheduled_at <= instant).order_by(AgentJob.priority.desc(), AgentJob.scheduled_at)
    if submitted_only:
        stmt = stmt.where(AgentJob.idempotency_key.startswith("ticket:"), AgentJob.project_id.is_not(None))
    if project_id is not None:
        stmt = stmt.where(AgentJob.project_id == project_id)
    if job_id is not None:
        stmt = stmt.where(AgentJob.id == job_id)
    return listing(db, stmt, AgentJob, *p)


@router.post("/{id}/claim")
def claim(id: UUID, data: Claim, db: Session = Depends(get_db)):
    job = claim_job(db, id, data.worker_id)
    return {"success": True, "message": "Operation completed successfully", "data": serialize(job) | {"lease_token": str(job.lease_token)}}


@router.post("/{id}/heartbeat")
def heartbeat(id: UUID, data: Lease, db: Session = Depends(get_db)):
    return ok(update_job(db, id, data, "heartbeat"))


@router.post("/{id}/progress")
def progress(id: UUID, data: Progress, db: Session = Depends(get_db)):
    return ok(update_job(db, id, data, "progress"))


@router.post("/{id}/complete")
def complete(id: UUID, data: Completion, db: Session = Depends(get_db)):
    return ok(update_job(db, id, data, "complete"))


@router.post("/{id}/fail")
def fail(id: UUID, data: Failure, db: Session = Depends(get_db)):
    return ok(update_job(db, id, data, "fail"))


@router.post("/{id}/defer")
def defer(id: UUID, data: Deferral, db: Session = Depends(get_db)):
    return ok(update_job(db, id, data, "defer"))


@router.post("/{id}/events")
def event(id: UUID, data: WorkerEvent, db: Session = Depends(get_db)):
    job = valid_lease(db, id, data.lease_token)
    existing = db.scalar(select(AuditEvent).where(AuditEvent.source_event_id == data.source_event_id))
    if existing:
        if existing.job_id != job.id:
            raise DomainError("CONFLICT", "Event identity already used", 409)
        return ok(existing)
    if not data.action.startswith("WORKER_") or any(word in str(data.details).lower() for word in ("password", "secret", "token", "credential")):
        raise DomainError("INVALID_EVENT", "Worker event or details not permitted", 400)
    entry = audit(db, data.action, job, ticket_id=job.ticket_id, job_id=job.id,
                  details=data.details, source_event_id=data.source_event_id)
    db.commit()
    return ok(entry)
