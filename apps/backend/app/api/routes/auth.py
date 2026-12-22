from datetime import UTC, datetime

import jwt
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import ok
from app.api.dependencies import current_user
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    verify_password,
)
from app.models import Tenant, User
from app.schemas.requests import Login
from app.services.workflows import audit

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login(data: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.email) == str(data.email).lower()))
    if not user or not verify_password(data.password, user.password_hash) or user.status != "ACTIVE":
        raise DomainError("UNAUTHORIZED", "Invalid credentials", 401)
    if user.role == "CUSTOMER":
        tenant = db.get(Tenant, user.tenant_id)
        if tenant is None or tenant.status != "ACTIVE":
            raise DomainError("UNAUTHORIZED", "Invalid credentials", 401)
    user.last_login_at = datetime.now(UTC)
    audit(db, "USER_LOGIN", user, actor=user, tenant_id=user.tenant_id)
    db.commit()
    return {"success": True, "message": "Operation completed successfully", "data": {"access_token": create_access_token(user.id), "refresh_token": create_refresh_token(user.id), "token_type": "bearer"}}


@router.post("/refresh")
def refresh(data: dict, db: Session = Depends(get_db)):
    try:
        user_id = decode_refresh_token(str(data.get("refresh_token", "")))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise DomainError("UNAUTHORIZED", "Invalid or expired refresh token", 401) from None
    user = db.get(User, user_id)
    if user is None or user.status != "ACTIVE":
        raise DomainError("UNAUTHORIZED", "Account unavailable", 401)
    return {"success": True, "message": "Operation completed successfully", "data": {"access_token": create_access_token(user.id), "refresh_token": create_refresh_token(user.id), "token_type": "bearer"}}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return ok(user)
