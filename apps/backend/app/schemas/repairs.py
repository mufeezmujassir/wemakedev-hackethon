from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class RepairCreate(BaseModel):
    pre_repair_gate_id: UUID
    repair_scope: dict[str, Any] = Field(min_length=1)

class RepairStart(BaseModel):
    worker_id: str = Field(min_length=1, max_length=150)
    lease_token: UUID

class RepairAttemptEvent(BaseModel):
    worker_id: str = Field(min_length=1, max_length=150)
    lease_token: UUID
    attempt_number: int = Field(ge=1, le=2)
    status: str = Field(pattern=r"^[A-Z_]{3,32}$")
    prompt_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    coding_agent_exit_code: int | None = None
    sanitized_stdout: str = Field(default="", max_length=65536)
    sanitized_stderr: str = Field(default="", max_length=65536)
    execution_duration_ms: int | None = None
    changed_file_summary: dict | None = None
    candidate_revision: str | None = None
    candidate_source_tree_hash: str | None = None
    test_evidence_ids: list[str] = Field(default_factory=list)
    promise_gate_id: UUID | None = None
    error_code: str | None = None


class PullRequestResult(BaseModel):
    branch: str = Field(min_length=1, max_length=255)
    candidate_revision: str = Field(min_length=1, max_length=120)
    number: int = Field(ge=1)
    url: str = Field(min_length=1, max_length=1000)


class RepairEvent(BaseModel):
    status: str = Field(pattern=r"^[A-Z_]{3,32}$")
    candidate_revision: str | None = None
    candidate_source_tree_hash: str | None = None
    error_code: str | None = None
    error_message: str | None = Field(default=None, max_length=500)
