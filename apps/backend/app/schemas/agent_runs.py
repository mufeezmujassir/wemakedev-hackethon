"""Bounded internal execution payloads. Never accept customer-visible evidence writes."""
from typing import Any, Literal
from uuid import UUID

from pydantic import AliasChoices, BaseModel, Field, field_validator, model_validator

RunStatus = Literal["PENDING", "RUNNING", "COMPLETED", "FAILED", "INTERRUPTED", "CANCELLED"]
RunStage = Literal["CONTEXT_LOADING", "TRIAGE", "INVESTIGATION", "VERIFICATION", "FINALIZING", "FINISHED"]


class LeaseIdentity(BaseModel):
    worker_id: str = Field(min_length=1, max_length=150)
    lease_token: UUID


class RunCreate(LeaseIdentity):
    provider: str | None = Field(default=None, max_length=120, validation_alias=AliasChoices("provider_name", "provider"))
    model: str | None = Field(default=None, max_length=120, validation_alias=AliasChoices("model_name", "model"))
    source_revision: str | None = Field(default=None, max_length=120)
    source_tree_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class RunPatch(LeaseIdentity):
    status: RunStatus | None = None
    current_stage: RunStage | None = Field(default=None, validation_alias=AliasChoices("current_stage", "stage"))
    total_steps: int | None = Field(default=None, ge=0)
    result: dict[str, Any] | None = None
    result_summary: str | dict[str, Any] | None = None
    outcome: str | None = Field(default=None, pattern=r"^[A-Z][A-Z_]{0,99}$")
    clarification_question: str | None = Field(default=None, min_length=1, max_length=2000)
    source_revision: str | None = Field(default=None, max_length=120)
    source_tree_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    provider: str | None = Field(default=None, max_length=120, validation_alias=AliasChoices("provider_name", "provider"))
    model: str | None = Field(default=None, max_length=120, validation_alias=AliasChoices("model_name", "model"))
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    error_code: str | None = Field(default=None, max_length=100)
    error_message: str | None = Field(default=None, max_length=500)

    @field_validator("result_summary", "result")
    @classmethod
    def bounded_result(cls, value):
        import json
        if value is not None and len(json.dumps(value)) > 16000:
            raise ValueError("Run result exceeds 16000 bytes")
        return value


class StepCreate(LeaseIdentity):
    step_key: str = Field(min_length=1, max_length=150)
    attempt_number: int = Field(default=1, ge=1, validation_alias=AliasChoices("attempt_number", "attempt"))
    sequence_number: int = Field(ge=1, validation_alias=AliasChoices("sequence_number", "sequence"))
    agent_name: str = Field(min_length=1, max_length=150)
    step_type: str = Field(min_length=1, max_length=100)
    status: RunStatus = "PENDING"
    input_summary: dict[str, Any] | None = Field(default=None, validation_alias=AliasChoices("input_summary", "summary"))
    validation: dict[str, Any] | None = None
    duration_ms: int = Field(default=0, ge=0)
    checkpoint_reference: str | None = Field(default=None, max_length=512)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)

    @field_validator("input_summary", mode="before")
    @classmethod
    def normalized_summary(cls, value):
        return {"text": value} if isinstance(value, str) else value


class StepPatch(LeaseIdentity):
    status: RunStatus | None = None
    output_summary: dict[str, Any] | None = Field(default=None, validation_alias=AliasChoices("output_summary", "summary"))
    validation: dict[str, Any] | None = None
    validation_errors: list[str] | None = Field(default=None, max_length=100)
    duration_ms: int | None = Field(default=None, ge=0)
    checkpoint_reference: str | None = Field(default=None, max_length=512)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)


    @field_validator("output_summary", mode="before")
    @classmethod
    def normalized_summary(cls, value):
        return {"text": value} if isinstance(value, str) else value


class EvidenceCreate(LeaseIdentity):
    evidence_key: str = Field(min_length=1, max_length=150)
    evidence_type: str = Field(pattern=r"^[A-Z][A-Z_]{0,99}$")
    summary: str = Field(min_length=1, max_length=2000)
    title: str | None = Field(default=None, max_length=250)
    step_id: UUID | None = None
    requirement_id: UUID | None = None
    test_case_id: UUID | None = None
    tool_name: str | None = Field(default=None, max_length=150)
    tool_arguments: dict[str, Any] | None = None
    stdout: str | None = Field(default=None, max_length=4000)
    stderr: str | None = Field(default=None, max_length=4000)
    source_revision: str | None = Field(default=None, max_length=120)
    source_reference: str | None = Field(default=None, max_length=512)
    content_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    actual_result: dict[str, Any] | None = None
    content: dict[str, Any] | None = None
    exit_code: int | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    metadata_json: dict[str, Any] = Field(default_factory=dict)

    @field_validator("tool_arguments", "actual_result", "content", "metadata_json")
    @classmethod
    def safe_json(cls, value):
        if value is not None:
            import json
            serialized = json.dumps(value)
            if len(serialized) > 4000 or any(key in serialized.lower() for key in ("password", "secret", "token", "credential", "api_key", "authorization")):
                raise ValueError("Evidence contains sensitive or oversized tool data")
        return value

    @model_validator(mode="after")
    def trustworthy_test_result_shape(self):
        # A valid lease authenticates the worker, not the truth of its report.
        # Do not infer a pass or independently verified defect from these fields.
        if self.evidence_type in ("TEST_EXECUTION", "TEST_FAILURE"):
            required = {"exit_code", "duration_ms", "timed_out", "infrastructure_failure"}
            result = self.actual_result
            if result is None and self.duration_ms is not None:
                result = {"exit_code": self.exit_code, "duration_ms": self.duration_ms,
                          "timed_out": self.metadata_json.get("timed_out"),
                          "infrastructure_failure": self.metadata_json.get("infrastructure_failure")}
                self.actual_result = result
            if self.tool_name != "run_approved_test" or not self.source_revision:
                raise ValueError("Test result requires approved test tool and source revision")
            if (not isinstance(result, dict) or set(result) != required
                    or type(result["timed_out"]) is not bool or type(result["infrastructure_failure"]) is not bool
                    or (result["exit_code"] is not None and type(result["exit_code"]) is not int)
                    or type(result["duration_ms"]) is not int or result["duration_ms"] < 0
                    or (self.exit_code is not None and self.exit_code != result["exit_code"])
                    or (self.duration_ms is not None and self.duration_ms != result["duration_ms"])):
                raise ValueError("TEST_EXECUTION requires matching structured worker tool results")
            self.exit_code = result["exit_code"]
            self.duration_ms = result["duration_ms"]
        return self

    @field_validator("stdout", "stderr")
    @classmethod
    def safe_text(cls, value):
        if value is not None and any(key in value.lower() for key in ("password", "secret", "token", "credential", "api_key", "authorization")):
            raise ValueError("Evidence contains sensitive tool output")
        return value
