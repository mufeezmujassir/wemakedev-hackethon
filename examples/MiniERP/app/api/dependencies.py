from __future__ import annotations

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..database import get_session
from ..models import Tenant, User
from ..policies import MiniERPError
from ..security import decode_token

bearer = HTTPBearer(auto_error=False)


def db_session():
    yield from get_session()


def current_actor(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(db_session)) -> User:
    if credentials is None:
        raise MiniERPError("Authentication required")
    try:
        actor_id = decode_token(credentials.credentials)
    except Exception as exc:
        raise MiniERPError("Invalid or expired session") from exc
    actor = db.get(User, actor_id)
    tenant = db.get(Tenant, actor.tenant_id) if actor else None
    if actor is None or not actor.is_active or tenant is None or not tenant.is_active:
        raise MiniERPError("Account unavailable")
    return actor


def manager(actor: User = Depends(current_actor)) -> User:
    if actor.role != "MANAGER":
        raise MiniERPError("Manager access required")
    return actor


def tenant_for_actor(db: Session, actor: User) -> Tenant:
    tenant = db.get(Tenant, actor.tenant_id)
    if tenant is None or not tenant.is_active:
        raise MiniERPError("Active tenant required")
    return tenant
