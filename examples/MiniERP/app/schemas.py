from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=8)


class OrderLineRequest(BaseModel):
    product_id: UUID
    quantity: int = Field(gt=0)


class OrderRequest(BaseModel):
    items: list[OrderLineRequest] = Field(min_length=1)
    authorize_backorder: bool = False


class AdjustmentRequest(BaseModel):
    quantity_delta: int


class RejectionRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class SupportTicketRequest(BaseModel):
    title: str = Field(min_length=1, max_length=250)
    description: str = Field(min_length=1)
    affected_module: str | None = Field(default=None, max_length=150)
    expected_behavior: str | None = None
    actual_behavior: str | None = None
    reproduction_steps: list[Any] = Field(default_factory=list)
    priority: str = "MEDIUM"


class SupportMessageRequest(BaseModel):
    message: str = Field(min_length=1)


class ContextPreview(BaseModel):
    module: str | None = None
    route: str | None = None
    operation: str | None = None
    error_message: str | None = None
    status_code: int | None = None
    reference: str | None = None
