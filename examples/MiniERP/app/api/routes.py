from __future__ import annotations

from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Inventory, Invoice, Product, SalesOrder, SalesOrderItem, Tenant, User
from ..passwords import verify_password
from ..policies import MiniERPError
from ..schemas import (
    AdjustmentRequest,
    LoginRequest,
    OrderRequest,
    RejectionRequest,
    SupportMessageRequest,
    SupportTicketRequest,
)
from ..security import create_token
from ..services import inventory as inventory_service
from ..services import invoices as invoice_service
from ..services import orders as order_service
from ..services.promisegate_client import PromiseGateClient
from .common import model_dict, ok, page
from .dependencies import current_actor, db_session, manager, tenant_for_actor

router = APIRouter()

PRODUCT_FIELDS = ("id", "sku", "name", "description", "unit_price_minor", "is_active", "tenant_id")
INVENTORY_FIELDS = ("id", "product_id", "quantity_available", "created_at", "updated_at")
ORDER_FIELDS = ("id", "order_number", "status", "is_backorder", "created_by", "approved_by", "rejected_by", "created_at", "updated_at", "stock_applied_at")
INVOICE_FIELDS = ("id", "order_id", "invoice_number", "subtotal_minor", "total_minor", "created_by", "created_at")


def _items(db, order_id):
    rows = db.scalars(select(SalesOrderItem).where(SalesOrderItem.order_id == order_id)).all()
    return [{"id": str(row.id), "product_id": str(row.product_id), "quantity": row.quantity, "unit_price_minor": row.unit_price_minor} for row in rows]


def _order(db, order):
    return {**model_dict(order, ORDER_FIELDS), "items": _items(db, order.id)}


def _handle(exc: MiniERPError):
    from fastapi import HTTPException
    raise HTTPException(status_code=400, detail={"code": "BUSINESS_RULE_VIOLATION", "message": str(exc)}) from exc


@router.get("/health")
def health():
    return {"status": "ok", "service": "minierp"}


@router.post("/api/v1/auth/login")
def login(data: LoginRequest, db: Session = Depends(db_session)):
    actor = db.scalar(select(User).where(func.lower(User.email) == data.email.lower()))
    if actor is None or not verify_password(data.password, actor.password_hash) or not actor.is_active:
        _handle(MiniERPError("Invalid credentials"))
    tenant = db.get(Tenant, actor.tenant_id)
    if tenant is None or not tenant.is_active:
        _handle(MiniERPError("Invalid credentials"))
    return ok({"access_token": create_token(actor.id), "token_type": "bearer", "actor": {"id": str(actor.id), "email": actor.email, "full_name": actor.full_name, "role": actor.role, "tenant_code": tenant.code, "tenant_name": tenant.name}})


@router.get("/api/v1/auth/me")
def me(actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    tenant = tenant_for_actor(db, actor)
    return ok({"id": str(actor.id), "email": actor.email, "full_name": actor.full_name, "role": actor.role, "tenant_code": tenant.code, "tenant_name": tenant.name})


@router.post("/api/v1/auth/logout")
def logout(actor: User = Depends(current_actor)):
    return ok({}, "Signed out")


@router.get("/api/v1/products")
def products(search: str | None = None, page_number: int = Query(1, alias="page", ge=1), page_size: int = Query(20, ge=1, le=100), actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    stmt = select(Product).where(Product.tenant_id == actor.tenant_id, Product.is_active.is_(True))
    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(Product.sku.ilike(pattern) | Product.name.ilike(pattern))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Product.sku).offset((page_number - 1) * page_size).limit(page_size)).all()
    return page([model_dict(row, PRODUCT_FIELDS) for row in rows], total, page_number, page_size)


@router.get("/api/v1/products/{product_id}")
def product(product_id: UUID, actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    item = db.scalar(select(Product).where(Product.id == product_id, Product.tenant_id == actor.tenant_id, Product.is_active.is_(True)))
    if item is None:
        _handle(MiniERPError("Product not found"))
    return ok(model_dict(item, PRODUCT_FIELDS))


@router.get("/api/v1/inventory")
def inventory(actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    rows = db.scalars(select(Inventory).where(Inventory.tenant_id == actor.tenant_id).order_by(Inventory.updated_at.desc())).all()
    return ok([model_dict(row, INVENTORY_FIELDS) for row in rows])


@router.get("/api/v1/inventory/{product_id}")
def inventory_one(product_id: UUID, actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    try:
        return ok(model_dict(inventory_service.get_inventory(db, actor.tenant_id, product_id), INVENTORY_FIELDS))
    except MiniERPError as exc:
        _handle(exc)


@router.post("/api/v1/inventory/{product_id}/adjust")
def inventory_adjust(product_id: UUID, data: AdjustmentRequest, actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    try:
        return ok(model_dict(inventory_service.adjust_stock(db, actor.tenant_id, actor.id, product_id, data.quantity_delta), INVENTORY_FIELDS))
    except MiniERPError as exc:
        _handle(exc)


@router.get("/api/v1/orders")
def orders(actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    rows = db.scalars(select(SalesOrder).where(SalesOrder.tenant_id == actor.tenant_id).order_by(SalesOrder.created_at.desc())).all()
    return ok([_order(db, row) for row in rows])


@router.post("/api/v1/orders")
def create_order(data: OrderRequest, actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    try:
        order = order_service.create_order(db, actor.tenant_id, actor.id, [item.model_dump() for item in data.items], data.authorize_backorder)
        return ok(_order(db, order), "Order created")
    except MiniERPError as exc:
        _handle(exc)


@router.get("/api/v1/orders/{order_id}")
def get_order(order_id: UUID, actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    try:
        return ok(_order(db, order_service.get_order(db, actor.tenant_id, order_id)))
    except MiniERPError as exc:
        _handle(exc)


@router.post("/api/v1/orders/{order_id}/approve")
def approve(order_id: UUID, actor: User = Depends(manager), db: Session = Depends(db_session)):
    try:
        return ok(_order(db, order_service.approve_order(db, actor.tenant_id, order_id, actor.id)), "Order approved")
    except MiniERPError as exc:
        _handle(exc)


@router.post("/api/v1/orders/{order_id}/reject")
def reject(order_id: UUID, data: RejectionRequest, actor: User = Depends(manager), db: Session = Depends(db_session)):
    try:
        return ok(_order(db, order_service.reject_order(db, actor.tenant_id, order_id, actor.id, data.reason)), "Order rejected")
    except MiniERPError as exc:
        _handle(exc)


@router.get("/api/v1/invoices")
def invoices(actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    rows = db.scalars(select(Invoice).where(Invoice.tenant_id == actor.tenant_id).order_by(Invoice.created_at.desc())).all()
    return ok([model_dict(row, INVOICE_FIELDS) for row in rows])


@router.get("/api/v1/invoices/{invoice_id}")
def get_invoice(invoice_id: UUID, actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    try:
        invoice = invoice_service.get_invoice(db, actor.tenant_id, invoice_id)
        return ok({**model_dict(invoice, INVOICE_FIELDS), "actual_total_minor": invoice.total_minor})
    except MiniERPError as exc:
        _handle(exc)


@router.post("/api/v1/orders/{order_id}/invoice")
def create_invoice(order_id: UUID, actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    try:
        invoice = invoice_service.create_invoice(db, actor.tenant_id, order_id, actor.id)
        return ok({**model_dict(invoice, INVOICE_FIELDS), "actual_total_minor": invoice.total_minor}, "Invoice created")
    except MiniERPError as exc:
        _handle(exc)


@router.get("/api/v1/policies")
def policies(actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    tenant = tenant_for_actor(db, actor)
    return ok({"tenant_code": tenant.code, "tenant_name": tenant.name, "allow_backorders": tenant.allow_backorders, "allow_manager_stock_override": tenant.allow_manager_stock_override, "requires_manager_order_approval": tenant.requires_manager_order_approval})


@router.get("/api/v1/dashboard/summary")
def dashboard(actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    tenant_id = actor.tenant_id
    return ok({"product_count": db.scalar(select(func.count()).select_from(Product).where(Product.tenant_id == tenant_id, Product.is_active.is_(True))) or 0,
               "inventory_units": db.scalar(select(func.coalesce(func.sum(Inventory.quantity_available), 0)).where(Inventory.tenant_id == tenant_id)) or 0,
               "pending_orders": db.scalar(select(func.count()).select_from(SalesOrder).where(SalesOrder.tenant_id == tenant_id, SalesOrder.status == "PENDING_APPROVAL")) or 0,
               "approved_orders": db.scalar(select(func.count()).select_from(SalesOrder).where(SalesOrder.tenant_id == tenant_id, SalesOrder.status == "APPROVED")) or 0,
               "invoiced_minor": db.scalar(select(func.coalesce(func.sum(Invoice.total_minor), 0)).where(Invoice.tenant_id == tenant_id)) or 0})


def _support_client():
    return PromiseGateClient()


@router.get("/api/v1/support/tickets")
def support_tickets(request: Request, actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    try:
        tenant = tenant_for_actor(db, actor)
        return ok(_support_client().list_tickets(tenant.code, correlation_id=request.headers.get("X-Correlation-ID", str(uuid4()))))
    except MiniERPError as exc:
        _handle(exc)


@router.post("/api/v1/support/tickets")
def support_create(data: SupportTicketRequest, request: Request, actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    try:
        tenant = tenant_for_actor(db, actor)
        payload = data.model_dump()
        payload["reproduction_steps"] = [step for step in payload["reproduction_steps"] if isinstance(step, (str, int, float, bool))][:20]
        return ok(_support_client().create_ticket(tenant.code, payload, correlation_id=request.headers.get("X-Correlation-ID", str(uuid4()))), "Support ticket submitted")
    except MiniERPError as exc:
        _handle(exc)


@router.get("/api/v1/support/tickets/{ticket_id}")
def support_ticket(ticket_id: UUID, request: Request, actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    try:
        tenant = tenant_for_actor(db, actor)
        return ok(_support_client().get_ticket(tenant.code, str(ticket_id), correlation_id=request.headers.get("X-Correlation-ID", str(uuid4()))))
    except MiniERPError as exc:
        _handle(exc)


@router.post("/api/v1/support/tickets/{ticket_id}/messages")
def support_message(ticket_id: UUID, data: SupportMessageRequest, request: Request, actor: User = Depends(current_actor), db: Session = Depends(db_session)):
    try:
        tenant = tenant_for_actor(db, actor)
        return ok(_support_client().add_message(tenant.code, str(ticket_id), data.message, correlation_id=request.headers.get("X-Correlation-ID", str(uuid4()))), "Message submitted")
    except MiniERPError as exc:
        _handle(exc)
