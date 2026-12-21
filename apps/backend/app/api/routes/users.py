from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import listing, ok, page_params
from app.api.dependencies import admin
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.core.security import hash_password
from app.models import Tenant, User
from app.schemas.requests import UserCreate, UserPatch, UserRole, UserStatus

router = APIRouter(prefix="/users", tags=["users"], dependencies=[Depends(admin)])


def validate_role(db, role, tenant_id):
    if (role == "CUSTOMER") != (tenant_id is not None):
        raise DomainError("INVALID_ROLE", "Customer requires tenant; staff cannot have tenant")
    if tenant_id and not db.get(Tenant, tenant_id):
        raise DomainError("NOT_FOUND", "Tenant not found", 404)


@router.post("", status_code=201)
def create(data: UserCreate, db: Session = Depends(get_db)):
    validate_role(db, data.role, data.tenant_id)
    user = User(full_name=data.full_name, email=str(data.email).lower(), password_hash=hash_password(data.password),
                role=data.role, tenant_id=data.tenant_id)
    db.add(user)
    db.commit()
    return ok(user)


@router.get("")
def all_users(p: tuple = Depends(page_params), db: Session = Depends(get_db)):
    return listing(db, select(User).order_by(User.created_at.desc()), User, *p)


@router.get("/{id}")
def one(id: UUID, db: Session = Depends(get_db)):
    user = db.get(User, id)
    if not user:
        raise DomainError("NOT_FOUND", "User not found", 404)
    return ok(user)


@router.patch("/{id}")
def patch(id: UUID, data: UserPatch, db: Session = Depends(get_db)):
    user = db.get(User, id)
    if not user:
        raise DomainError("NOT_FOUND", "User not found", 404)
    for key, value in data.model_dump(exclude_unset=True).items():
        if key == "password":
            user.password_hash = hash_password(value)
        else:
            setattr(user, key, str(value).lower() if key == "email" else value)
    db.commit()
    db.refresh(user)
    return ok(user)


@router.patch("/{id}/status")
def status(id: UUID, data: UserStatus, db: Session = Depends(get_db)):
    user = db.get(User, id)
    if not user:
        raise DomainError("NOT_FOUND", "User not found", 404)
    user.status = data.status
    db.commit()
    return ok(user)


@router.patch("/{id}/role")
def role(id: UUID, data: UserRole, db: Session = Depends(get_db)):
    user = db.get(User, id)
    if not user:
        raise DomainError("NOT_FOUND", "User not found", 404)
    validate_role(db, data.role, data.tenant_id)
    user.role, user.tenant_id = data.role, data.tenant_id
    db.commit()
    return ok(user)
