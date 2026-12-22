from uuid import UUID

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import ok
from app.api.dependencies import current_user, staff, worker
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.models import AgentJob, AgentRun, RepairRun, User
from app.schemas.agent_runs import RunCreate
from app.schemas.promise_gates import CandidateEvaluation
from app.schemas.repairs import PullRequestResult, RepairAttemptEvent, RepairCreate
from app.services import agent_runs
from app.services.commercial import project_access
from app.services.promise_gate import evaluate_candidate
from app.services.repairs import (
    create_repair,
    finalize_repair,
    record_attempt,
    record_pull_request,
)

internal = APIRouter(prefix="/internal/investigations", tags=["repairs"], dependencies=[Depends(worker)])
review = APIRouter(prefix="/repair-runs", tags=["repairs"], dependencies=[Depends(staff)])
internal_repair = APIRouter(prefix="/internal/repairs", tags=["repairs"], dependencies=[Depends(worker)])

def identity(x_worker_id: str = Header(min_length=1), x_lease_token: UUID = Header()):
    return RunCreate(worker_id=x_worker_id, lease_token=x_lease_token)

@internal.post("/{run_id}/repairs", status_code=201)
def start_repair(run_id: UUID, data: RepairCreate, auth: RunCreate = Depends(identity), db: Session = Depends(get_db)):
    run = db.get(AgentRun, run_id)
    if run is None: raise DomainError("NOT_FOUND", "Investigation run not found", 404)
    agent_runs.leased(db, run.job_id, auth)
    if run.worker_id != auth.worker_id or run.lease_token != auth.lease_token: raise DomainError("STALE_LEASE", "Run belongs to another lease", 409)
    return ok(create_repair(db, run_id, data.pre_repair_gate_id, data.repair_scope))

@internal_repair.post("/{repair_id}/attempts")
def attempt(repair_id: UUID, data: RepairAttemptEvent, db: Session = Depends(get_db)):
    return ok(record_attempt(db, repair_id, data))


@internal_repair.post("/{repair_id}/candidate")
def candidate(repair_id: UUID, data: CandidateEvaluation, auth: RunCreate = Depends(identity), db: Session = Depends(get_db)):
    repair = db.get(RepairRun, repair_id)
    if repair is None: raise DomainError("NOT_FOUND", "Repair run not found", 404)
    run = db.get(AgentRun, repair.investigation_run_id)
    if run is None: raise DomainError("NOT_FOUND", "Investigation run not found", 404)
    agent_runs.leased(db, run.job_id, auth)
    if run.worker_id != auth.worker_id or run.lease_token != auth.lease_token: raise DomainError("STALE_LEASE", "Repair belongs to another lease", 409)
    if data.pre_repair_evaluation_id != repair.pre_repair_gate_id: raise DomainError("INVALID_RELATIONSHIP", "Candidate authorization does not match repair", 409)
    candidate = data.model_dump(mode="json")
    evaluation = evaluate_candidate(db, repair.pre_repair_gate_id, candidate)
    finalize_repair(db, repair_id, candidate, evaluation)
    return ok(evaluation)


@internal_repair.get("/resumable")
def resumable(auth: RunCreate = Depends(identity), db: Session = Depends(get_db)):
    rows = db.scalars(select(RepairRun).join(AgentJob, RepairRun.job_id == AgentJob.id).where(
        (RepairRun.status.in_(("AUTHORIZED", "PREPARING_WORKSPACE", "REPAIRING", "TESTING", "QUALITY_CHECK", "GATE_EVALUATION"))
         | ((RepairRun.status == "READY_FOR_PR") & (RepairRun.final_outcome == "CANDIDATE_PASSED"))),
        AgentJob.worker_id == auth.worker_id, AgentJob.lease_token == auth.lease_token,
        AgentJob.status.in_(("CLAIMED", "RUNNING")),
    ).order_by(RepairRun.created_at)).all()
    return {"success": True, "data": rows}


@internal_repair.post("/{repair_id}/pull-request")
def pull_request(repair_id: UUID, data: PullRequestResult, auth: RunCreate = Depends(identity), db: Session = Depends(get_db)):
    repair = db.get(RepairRun, repair_id)
    if repair is None: raise DomainError("NOT_FOUND", "Repair run not found", 404)
    run = db.get(AgentRun, repair.investigation_run_id)
    if run is None: raise DomainError("NOT_FOUND", "Investigation run not found", 404)
    agent_runs.leased(db, run.job_id, auth)
    if run.worker_id != auth.worker_id or run.lease_token != auth.lease_token: raise DomainError("STALE_LEASE", "Repair belongs to another lease", 409)
    return ok(record_pull_request(db, repair_id, data))


@review.get("")
def list_repairs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(RepairRun).order_by(RepairRun.created_at.desc())).all()
    visible = []
    for row in rows:
        try: project_access(db, row.project_id, user)
        except DomainError: continue
        visible.append(row)
    return {"success": True, "data": visible}

@review.get("/{repair_id}")
def get_repair(repair_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(RepairRun, repair_id)
    if row is None: raise DomainError("NOT_FOUND", "Repair run not found", 404)
    project_access(db, row.project_id, user)
    return ok(row)
