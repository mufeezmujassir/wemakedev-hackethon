"""Authenticated Promise Gate APIs; decisions are made by backend policy code."""
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import ok
from app.api.dependencies import current_user, staff, worker
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.models import (
    AgentRun,
    PromiseGateEvaluation,
    PromiseGateRequirementCheck,
    User,
)
from app.schemas.agent_runs import RunCreate
from app.schemas.promise_gates import CandidateEvaluation, PreRepairAuthorization
from app.services import agent_runs
from app.services.commercial import project_access
from app.services.promise_gate import authorize_repair, evaluate_candidate

internal = APIRouter(prefix="/internal/investigations", tags=["promise-gates"], dependencies=[Depends(worker)])
review = APIRouter(prefix="/promise-gates", tags=["promise-gates"], dependencies=[Depends(staff)])


def identity(x_worker_id: str = Header(min_length=1), x_lease_token: UUID = Header()):
    return RunCreate(worker_id=x_worker_id, lease_token=x_lease_token)


@internal.post("/{run_id}/authorize-repair")
def authorize(run_id: UUID, data: PreRepairAuthorization, auth: RunCreate = Depends(identity), db: Session = Depends(get_db)):
    run = db.get(AgentRun, run_id)
    if run is None:
        raise DomainError("NOT_FOUND", "Investigation run not found", 404)
    agent_runs.leased(db, run.job_id, auth)
    if run.worker_id != auth.worker_id or run.lease_token != auth.lease_token:
        raise DomainError("STALE_LEASE", "Run belongs to another lease", 409)
    return ok(authorize_repair(db, run_id, data.repair_scope.model_dump(mode="json")))


@review.post("/{gate_id}/evaluate-candidate")
def candidate(gate_id: UUID, data: CandidateEvaluation, user: User = Depends(current_user), db: Session = Depends(get_db)):
    gate = db.get(PromiseGateEvaluation, gate_id)
    if gate is None:
        raise DomainError("NOT_FOUND", "Promise Gate evaluation not found", 404)
    project_access(db, gate.project_id, user, write=True)
    if gate_id != data.pre_repair_evaluation_id:
        raise DomainError("INVALID_RELATIONSHIP", "Candidate must reference the selected authorization", 409)
    return ok(evaluate_candidate(db, gate_id, data.model_dump(mode="json")))


@review.get("")
def list_gates(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(PromiseGateEvaluation).order_by(PromiseGateEvaluation.created_at.desc())).all()
    visible = []
    for row in rows:
        try:
            project_access(db, row.project_id, user)
        except DomainError:
            continue
        visible.append(row)
    return {"success": True, "data": visible}


@review.get("/{gate_id}")
def get_gate(gate_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    gate = db.get(PromiseGateEvaluation, gate_id)
    if gate is None:
        raise DomainError("NOT_FOUND", "Promise Gate evaluation not found", 404)
    project_access(db, gate.project_id, user)
    return ok(gate)


@review.get("/{gate_id}/requirements")
def gate_checks(gate_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    gate = db.get(PromiseGateEvaluation, gate_id)
    if gate is None:
        raise DomainError("NOT_FOUND", "Promise Gate evaluation not found", 404)
    project_access(db, gate.project_id, user)
    return {"success": True, "data": db.scalars(select(PromiseGateRequirementCheck).where(PromiseGateRequirementCheck.evaluation_id == gate_id)).all()}
