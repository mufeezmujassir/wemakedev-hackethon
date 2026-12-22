from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.common import listing, ok, page_params
from app.api.dependencies import admin, current_user, scoped_requirement, staff
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.models import Requirement, User
from app.schemas.requests import Approval, RequirementCreate, Retirement
from app.services.commercial import visible_project_scope
from app.services.workflows import approve_requirement, audit, now, propose_requirement

router = APIRouter(prefix="/requirements", tags=["requirements"])


@router.post("", status_code=201)
def create(data: RequirementCreate, user: User = Depends(staff), db: Session = Depends(get_db)):
    return ok(propose_requirement(db, data, user))


@router.get("")
def all_requirements(p: tuple = Depends(page_params), user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Requirement).where(visible_project_scope(Requirement.project_id, user))
    if user.role == "CUSTOMER":
        stmt = stmt.where(Requirement.status == "ACTIVE", or_(Requirement.tenant_id == user.tenant_id, Requirement.tenant_id.is_(None)))
    return listing(db, stmt.order_by(Requirement.created_at.desc()), Requirement, *p)


@router.get("/{id}")
def one(id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(scoped_requirement(db, id, user))


@router.post("/{id}/versions", status_code=201)
def version(id: UUID, data: RequirementCreate, user: User = Depends(staff), db: Session = Depends(get_db)):
    previous = scoped_requirement(db, id, user)
    if previous.status not in ("ACTIVE", "PROPOSED"):
        raise DomainError("INVALID_STATE", "Cannot revise retired or superseded version", 409)
    return ok(propose_requirement(db, data, user, previous=previous))


@router.get("/{id}/history")
def history(id: UUID, p: tuple = Depends(page_params), user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = scoped_requirement(db, id, user)
    stmt = select(Requirement).where(Requirement.requirement_key == item.requirement_key)
    if user.role == "CUSTOMER":
        stmt = stmt.where(Requirement.status == "ACTIVE")
    return listing(db, stmt.order_by(Requirement.version), Requirement, *p)


@router.post("/{id}/approve")
def approve(id: UUID, data: Approval, user: User = Depends(admin), db: Session = Depends(get_db)):
    return ok(approve_requirement(db, scoped_requirement(db, id, user), user, data.notes))


@router.post("/{id}/retire")
def retire(id: UUID, data: Retirement, user: User = Depends(admin), db: Session = Depends(get_db)):
    item = scoped_requirement(db, id, user)
    if item.status != "ACTIVE":
        raise DomainError("INVALID_STATE", "Only active versions can be retired", 409)
    item.status, item.retired_by, item.retired_at, item.retirement_reason = "RETIRED", user.id, now(), data.reason
    audit(db, "REQUIREMENT_RETIRED", item, actor=user, tenant_id=item.tenant_id)
    db.commit()
    return ok(item)
