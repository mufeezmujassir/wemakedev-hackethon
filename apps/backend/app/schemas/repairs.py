from typing import Any
from uuid import UUID
from pydantic import BaseModel, Field

class RepairCreate(BaseModel):
    pre_repair_gate_id: UUID
    repair_scope: dict[str, Any] = Field(min_length=1)

class RepairStart(BaseModel):
    worker_id: str = Field(min_length=1, max_length=150)
    lease_token: UUID

class RepairEvent(BaseModel):
    status: str = Field(pattern=r"^[A-Z_]{3,32}$")
    candidate_revision: str | None = None
    candidate_source_tree_hash: str | None = None
    error_code: str | None = None
    error_message: str | None = Field(default=None, max_length=500)
