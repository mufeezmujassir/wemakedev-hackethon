from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import listing, ok, page_params
from app.api.dependencies import admin
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.models import Tenant
from app.schemas.requests import TenantCreate, TenantPatch

router = APIRouter(prefix="/tenants", tags=["tenants"], dependencies=[Depends(admin)])


def clean_configuration(config):
    def contains_credential(value):
        if isinstance(value, dict):
            return any(any(word in str(key).lower() for word in ("password", "secret", "token", "credential", "api_key"))
                       or contains_credential(child) for key, child in value.items())
        if isinstance(value, list):
            return any(contains_credential(child) for child in value)
        return False
    if contains_credential(config):
        raise DomainError("INVALID_CONFIGURATION", "Credentials cannot be stored in tenant configuration")
    return config


@router.post("", status_code=201)
def create(data: TenantCreate, db: Session = Depends(get_db)):
    tenant = Tenant(**(data.model_dump() | {"configuration": clean_configuration(data.configuration)}))
    db.add(tenant)
    db.commit()
    return ok(tenant)


@router.get("")
def all_tenants(p: tuple = Depends(page_params), db: Session = Depends(get_db)):
    return listing(db, select(Tenant).order_by(Tenant.created_at.desc()), Tenant, *p)


@router.get("/{id}")
def one(id: UUID, db: Session = Depends(get_db)):
    tenant = db.get(Tenant, id)
    if not tenant:
        raise DomainError("NOT_FOUND", "Tenant not found", 404)
    return ok(tenant)


@router.patch("/{id}")
def patch(id: UUID, data: TenantPatch, db: Session = Depends(get_db)):
    tenant = db.get(Tenant, id)
    if not tenant:
        raise DomainError("NOT_FOUND", "Tenant not found", 404)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(tenant, key, clean_configuration(value) if key == "configuration" else value)
    db.commit()
    return ok(tenant)
