"""Per-request identity, tenant and worker authorization."""
from hmac import compare_digest
from uuid import UUID

import jwt
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.core.security import decode_access_token
from app.models import Tenant, User

bearer = HTTPBearer(auto_error=False)


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise DomainError("UNAUTHORIZED", "Authentication required", 401)
    try:
        identity = decode_access_token(credentials.credentials)
    except (jwt.InvalidTokenError, ValueError):
        raise DomainError("UNAUTHORIZED", "Invalid access token", 401) from None
    user = db.get(User, identity)
    if user is None or user.status != "ACTIVE":
        raise DomainError("UNAUTHORIZED", "Account unavailable", 401)
    if user.role == "CUSTOMER":
        tenant = db.get(Tenant, user.tenant_id) if user.tenant_id else None
        if tenant is None or tenant.status != "ACTIVE":
            raise DomainError("UNAUTHORIZED", "Account unavailable", 401)
    return user


def staff(user: User = Depends(current_user)) -> User:
    if user.role not in ("QA_ENGINEER", "ADMIN"):
        raise DomainError("FORBIDDEN", "Staff access required", 403)
    return user


def admin(user: User = Depends(current_user)) -> User:
    if user.role != "ADMIN":
        raise DomainError("FORBIDDEN", "Administrator access required", 403)
    return user


def worker(x_internal_token: str | None = Header(default=None)) -> None:
    if not x_internal_token or not compare_digest(x_internal_token, get_settings().internal_api_token):
        raise DomainError("UNAUTHORIZED", "Invalid worker credential", 401)


def scoped_ticket(db: Session, ticket_id: UUID, user: User):
    from app.models import Ticket
    ticket = db.get(Ticket, ticket_id)
    if ticket is None or (user.role == "CUSTOMER" and ticket.tenant_id != user.tenant_id):
        raise DomainError("NOT_FOUND", "Ticket not found", 404)
    if ticket.project_id:
        from app.services.commercial import project_access
        project_access(db, ticket.project_id, user)
    return ticket


def scoped_requirement(db: Session, requirement_id: UUID, user: User):
    from app.models import Requirement
    item = db.get(Requirement, requirement_id)
    if item is None or (user.role == "CUSTOMER" and (item.status != "ACTIVE" or item.tenant_id not in (None, user.tenant_id))):
        raise DomainError("NOT_FOUND", "Requirement not found", 404)
    if item.project_id:
        from app.services.commercial import project_access
        project_access(db, item.project_id, user)
    return item
