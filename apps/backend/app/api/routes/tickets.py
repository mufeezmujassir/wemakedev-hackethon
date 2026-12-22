from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import listing, ok, page_params
from app.api.dependencies import current_user, scoped_ticket
from app.core.database import get_db
from app.models import Ticket, TicketMessage, User
from app.schemas.requests import MessageCreate, TicketCreate, TicketPatch
from app.services.commercial import visible_project_scope
from app.services.workflows import add_message, create_ticket, update_ticket

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.post("", status_code=201)
def create(data: TicketCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(create_ticket(db, data, user))


@router.get("")
def all_tickets(p: tuple = Depends(page_params),
                status: Literal["RECEIVED", "TRIAGING", "INVESTIGATING", "AWAITING_INFORMATION", "REPRODUCED", "REPAIRING", "VERIFYING", "AWAITING_REVIEW", "DEPLOYED", "RESOLVED", "ESCALATED", "CLOSED"] | None = None,
                sort_by: Literal["created_at", "priority", "status"] = "created_at",
                order: Literal["asc", "desc"] = "desc",
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Ticket).where(visible_project_scope(Ticket.project_id, user))
    if user.role == "CUSTOMER":
        stmt = stmt.where(Ticket.tenant_id == user.tenant_id)
    if status:
        stmt = stmt.where(Ticket.status == status)
    column = getattr(Ticket, sort_by)
    return listing(db, stmt.order_by(column.desc() if order == "desc" else column.asc(), Ticket.id), Ticket, *p)


@router.get("/{id}")
def one(id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(scoped_ticket(db, id, user))


@router.patch("/{id}")
def patch(id: UUID, data: TicketPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(update_ticket(db, scoped_ticket(db, id, user), data, user))


@router.post("/{id}/messages", status_code=201)
def message(id: UUID, data: MessageCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(add_message(db, scoped_ticket(db, id, user), data, user))


@router.get("/{id}/messages")
def messages(id: UUID, p: tuple = Depends(page_params), user: User = Depends(current_user), db: Session = Depends(get_db)):
    scoped_ticket(db, id, user)
    stmt = select(TicketMessage).where(TicketMessage.ticket_id == id)
    if user.role == "CUSTOMER":
        stmt = stmt.where(TicketMessage.visibility == "PUBLIC")
    return listing(db, stmt.order_by(TicketMessage.created_at), TicketMessage, *p)


@router.get("/{id}/timeline")
def timeline(id: UUID, p: tuple = Depends(page_params), user: User = Depends(current_user), db: Session = Depends(get_db)):
    scoped_ticket(db, id, user)
    # Audit details are internal evidence, not customer-facing timeline material.
    return messages(id, p, user, db)
