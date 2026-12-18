from uuid import UUID
from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.common import listing, ok
from app.api.dependencies import current_user, staff, worker
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.models import AgentRun, RepairRun, User
from app.schemas.agent_runs import RunCreate
from app.schemas.repairs import RepairCreate
from app.services import agent_runs
from app.services.commercial import project_access
from app.services.repairs import create_repair

internal = APIRouter(prefix="/internal/investigations", tags=["repairs"], dependencies=[Depends(worker)])
review = APIRouter(prefix="/repair-runs", tags=["repairs"], dependencies=[Depends(staff)])

def identity(x_worker_id: str = Header(min_length=1), x_lease_token: UUID = Header()):
    return RunCreate(worker_id=x_worker_id, lease_token=x_lease_token)

@internal.post("/{run_id}/repairs", status_code=201)
def start_repair(run_id: UUID, data: RepairCreate, auth: RunCreate = Depends(identity), db: Session = Depends(get_db)):
    run = db.get(AgentRun, run_id)
    if run is None: raise DomainError("NOT_FOUND", "Investigation run not found", 404)
    agent_runs.leased(db, run.job_id, auth)
    if run.worker_id != auth.worker_id or run.lease_token != auth.lease_token: raise DomainError("STALE_LEASE", "Run belongs to another lease", 409)
    return ok(create_repair(db, run_id, data.pre_repair_gate_id, data.repair_scope))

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
