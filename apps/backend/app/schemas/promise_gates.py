from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class RepairScope(BaseModel):
    source_paths: list[str] = Field(min_length=1)
    proposed_strategy: str = Field(min_length=1, max_length=2000)
    requirement_ids: list[UUID] = Field(min_length=1)
    expected_behavior: str = Field(min_length=1)
    observed_behavior: str = Field(min_length=1)
    protected_test_ids: list[UUID] = Field(default_factory=list)
    policy: Literal["BUG_FIX_ONLY"]


class PreRepairAuthorization(BaseModel):
    repair_scope: RepairScope


class CandidateEvaluation(BaseModel):
    pre_repair_evaluation_id: UUID
    candidate_reference: str = Field(min_length=1, max_length=512)
    candidate_revision: str = Field(min_length=1, max_length=120)
    candidate_source_tree_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    modified_paths: list[str] = Field(default_factory=list)
    protected_path_hashes: dict[str, str] = Field(default_factory=dict)
    target_test: dict[str, Any] = Field(default_factory=dict)
    protected_tests: dict[str, Any] = Field(default_factory=dict)
    sonarqube_status: Literal["PASSED", "FAILED", "PENDING", "UNAVAILABLE", "NOT_EXECUTED", "NONE"] = "NOT_EXECUTED"
    sonarqube_source_identity: str | None = None
