"""Worker-only execution writes and independent staff-only review."""
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import listing, ok, page_params
from app.api.dependencies import current_user, staff, worker
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.models import (
    AgentExecutionStep,
    AgentJob,
    AgentRun,
    InvestigationEvidence,
    Ticket,
    User,
)
from app.repositories.agent_runs import context, latest
from app.schemas.agent_runs import (
    EvidenceCreate,
    RunCreate,
    RunPatch,
    StepCreate,
    StepPatch,
)
from app.services import agent_runs as service
from app.services.commercial import project_access, visible_project_scope
from app.services.workflows import audit, now

internal = APIRouter(prefix="/internal", tags=["internal"], dependencies=[Depends(worker)])
review = APIRouter(prefix="/agent-runs", tags=["agent-runs"], dependencies=[Depends(staff)])
ticket_review = APIRouter(prefix="/tickets", tags=["agent-runs"], dependencies=[Depends(staff)])


def read_identity(x_worker_id: str = Header(min_length=1), x_lease_token: UUID = Header()):
    return RunCreate(worker_id=x_worker_id, lease_token=x_lease_token)


def required(db, model, identity):
    item = db.get(model, identity)
    if item is None:
        raise DomainError("NOT_FOUND", "Resource not found", 404)
    return item


@internal.get("/jobs/{job_id}/context")
def job_context(job_id: UUID, identity: RunCreate = Depends(read_identity), db: Session = Depends(get_db)):
    job = service.leased(db, job_id, identity)
    return {"success": True, "data": context(db, job)}


@internal.post("/jobs/{job_id}/runs", status_code=201)
def create_run(job_id: UUID, data: RunCreate, db: Session = Depends(get_db)):
    return ok(service.start(db, job_id, data))


@internal.get("/jobs/{job_id}/runs/latest")
def latest_run(job_id: UUID, identity: RunCreate = Depends(read_identity), db: Session = Depends(get_db)):
    service.leased(db, job_id, identity)
    run = latest(db, job_id)
    if run and (run.lease_token != identity.lease_token or run.worker_id != identity.worker_id):
        raise DomainError("STALE_LEASE", "Run belongs to another lease", 409)
    return ok(run)


@internal.patch("/runs/{run_id}")
def patch_run(run_id: UUID, data: RunPatch, db: Session = Depends(get_db)):
    return ok(service.change_run(db, run_id, data))


@internal.post("/runs/{run_id}/steps", status_code=201)
def create_step(run_id: UUID, data: StepCreate, db: Session = Depends(get_db)):
    return ok(service.add_step(db, run_id, data))


@internal.patch("/steps/{step_id}")
def patch_step(step_id: UUID, data: StepPatch, db: Session = Depends(get_db)):
    return ok(service.change_step(db, step_id, data))


@internal.post("/runs/{run_id}/evidence", status_code=201)
def create_evidence(run_id: UUID, data: EvidenceCreate, db: Session = Depends(get_db)):
    return ok(service.add_evidence(db, run_id, data))


@internal.get("/runs/{run_id}/evidence")
def list_worker_evidence(run_id: UUID, identity: RunCreate = Depends(read_identity), p: tuple = Depends(page_params), db: Session = Depends(get_db)):
    run = required(db, AgentRun, run_id)
    service.leased(db, run.job_id, identity)
    if run.lease_token != identity.lease_token or run.worker_id != identity.worker_id:
        raise DomainError("STALE_LEASE", "Run belongs to another lease", 409)
    return listing(db, select(InvestigationEvidence).where(InvestigationEvidence.run_id == run_id)
                   .order_by(InvestigationEvidence.created_at, InvestigationEvidence.id), InvestigationEvidence, *p)


def review_record(db, model, identity, user):
    row = required(db, model, identity)
    if row.project_id:
        project_access(db, row.project_id, user)
    return row


@review.get("")
def runs(user: User = Depends(current_user), p: tuple = Depends(page_params), db: Session = Depends(get_db)):
    return listing(db, select(AgentRun).where(visible_project_scope(AgentRun.project_id, user)).order_by(AgentRun.created_at.desc()), AgentRun, *p)


@review.post("/jobs/{job_id}/retry")
def retry_failed_job(job_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    job = required(db, AgentJob, job_id)
    if user.role != "ADMIN" or job.project_id is None:
        raise DomainError("FORBIDDEN", "Platform administrator and project ownership required", 403)
    project_access(db, job.project_id, user, write=True)
    if job.status != "FAILED" or job.attempt_count >= job.max_attempts:
        raise DomainError("INVALID_STATE", "Only bounded failed jobs can be retried", 409)
    job.status = "RETRY_PENDING"
    job.scheduled_at = now()
    audit(db, "JOB_RETRY_APPROVED", job, actor=user, ticket_id=job.ticket_id, job_id=job.id)
    db.commit()
    return ok(job)


@review.get("/{run_id}")
def run(run_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(review_record(db, AgentRun, run_id, user))


@review.get("/{run_id}/steps")
def steps(run_id: UUID, user: User = Depends(current_user), p: tuple = Depends(page_params), db: Session = Depends(get_db)):
    review_record(db, AgentRun, run_id, user)
    return listing(db, select(AgentExecutionStep).where(AgentExecutionStep.run_id == run_id)
                   .order_by(AgentExecutionStep.sequence_number, AgentExecutionStep.attempt_number), AgentExecutionStep, *p)


@review.get("/{run_id}/evidence")
def evidence(run_id: UUID, user: User = Depends(current_user), p: tuple = Depends(page_params), db: Session = Depends(get_db)):
    review_record(db, AgentRun, run_id, user)
    return listing(db, select(InvestigationEvidence).where(InvestigationEvidence.run_id == run_id)
                   .order_by(InvestigationEvidence.created_at, InvestigationEvidence.id), InvestigationEvidence, *p)


@ticket_review.get("/{ticket_id}/agent-runs")
def ticket_runs(ticket_id: UUID, user: User = Depends(current_user), p: tuple = Depends(page_params), db: Session = Depends(get_db)):
    review_record(db, Ticket, ticket_id, user)
    return listing(db, select(AgentRun).join(AgentJob).where(AgentJob.ticket_id == ticket_id)
                   .order_by(AgentRun.created_at.desc()), AgentRun, *p)
