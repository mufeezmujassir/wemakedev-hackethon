from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import listing, ok, page_params
from app.api.dependencies import admin, current_user, scoped_requirement, staff
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.models import TestCase, User
from app.schemas.requests import Approval, Retirement, TestCaseCreate
from app.services.workflows import audit, now, propose_test

router = APIRouter(tags=["test-cases"])


def visible_test(db, id, user):
    item = db.get(TestCase, id)
    if not item:
        raise DomainError("NOT_FOUND", "Test case not found", 404)
    scoped_requirement(db, item.requirement_id, user)
    if user.role == "CUSTOMER" and item.status != "ACTIVE":
        raise DomainError("NOT_FOUND", "Test case not found", 404)
    return item


@router.post("/requirements/{id}/test-cases", status_code=201)
def create(id: UUID, data: TestCaseCreate, user: User = Depends(staff), db: Session = Depends(get_db)):
    return ok(propose_test(db, scoped_requirement(db, id, user), data, user))


@router.get("/requirements/{id}/test-cases")
def all_tests(id: UUID, p: tuple = Depends(page_params), user: User = Depends(current_user), db: Session = Depends(get_db)):
    scoped_requirement(db, id, user)
    stmt = select(TestCase).where(TestCase.requirement_id == id)
    if user.role == "CUSTOMER":
        stmt = stmt.where(TestCase.status == "ACTIVE")
    return listing(db, stmt.order_by(TestCase.created_at), TestCase, *p)


@router.get("/test-cases/{id}")
def one(id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(visible_test(db, id, user))


@router.post("/test-cases/{id}/versions", status_code=201)
def version(id: UUID, data: TestCaseCreate, user: User = Depends(staff), db: Session = Depends(get_db)):
    previous = visible_test(db, id, user)
    return ok(propose_test(db, scoped_requirement(db, previous.requirement_id, user), data, user, previous))


@router.post("/test-cases/{id}/approve")
def approve(id: UUID, data: Approval, user: User = Depends(admin), db: Session = Depends(get_db)):
    item = visible_test(db, id, user)
    if item.status != "DRAFT":
        raise DomainError("INVALID_STATE", "Only draft tests can be approved", 409)
    active = db.scalar(select(TestCase).where(TestCase.test_case_key == item.test_case_key, TestCase.status == "ACTIVE"))
    if active:
        active.status = "SUPERSEDED"
        db.flush()
    item.status, item.approved_by, item.approved_at = "ACTIVE", user.id, now()
    audit(db, "TEST_CASE_APPROVED", item, actor=user)
    db.commit()
    return ok(item)


@router.post("/test-cases/{id}/retire")
def retire(id: UUID, data: Retirement, user: User = Depends(admin), db: Session = Depends(get_db)):
    item = visible_test(db, id, user)
    if item.status != "ACTIVE":
        raise DomainError("INVALID_STATE", "Only active tests can be retired", 409)
    item.status = "RETIRED"
    db.commit()
    return ok(item)
