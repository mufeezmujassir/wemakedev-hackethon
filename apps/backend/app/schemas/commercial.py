"""Validated organization and project administration contracts."""
import json
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=100)


class ProjectCreate(BaseModel):
    organization_id: UUID
    project_code: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{1,79}$")
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    default_branch: str = Field(default="main", min_length=1, max_length=150)
    execution_policy: Literal["BUG_FIX_ONLY"] = "BUG_FIX_ONLY"


class MembershipCreate(BaseModel):
    user_id: UUID
    role: Literal["ORGANIZATION_ADMIN", "PROJECT_MANAGER", "REQUIREMENT_APPROVER", "DEVELOPER", "QA_ENGINEER", "SUPPORT_AGENT", "CUSTOMER"]


class ProjectCustomerCreate(BaseModel):
    customer_tenant_id: UUID


class RepositoryCreate(BaseModel):
    repository_name: str = Field(min_length=1, max_length=150)
    provider: Literal["LOCAL_WORKSPACE", "GITHUB", "GIT"]
    repository_url: str | None = Field(default=None, max_length=500)
    workspace_reference: str = Field(min_length=1, max_length=500)
    default_branch: str = Field(default="main", min_length=1, max_length=150)
    technology_stack: list[str] = Field(default_factory=list, max_length=30)
    credential_reference: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def github_identity(self):
        if self.provider == "GITHUB" and not re.fullmatch(
            r"https://github[.]com/[A-Za-z0-9-]+/[A-Za-z0-9_][A-Za-z0-9._-]*", self.repository_url or ""
        ):
            raise ValueError("Use a credential-free https://github.com/owner/repository URL")
        return self

    @field_validator("workspace_reference")
    @classmethod
    def relative_workspace(cls, value: str) -> str:
        if value.startswith(("/", "\\")) or ":" in value or ".." in value.split("/") or ".." in value.split("\\"):
            raise ValueError("workspace_reference must be a managed relative workspace")
        return value.replace("\\", "/")


class ExecutionProfileCreate(BaseModel):
    repository_id: UUID
    runner_type: Literal["PYTEST", "NPM_TEST", "VITEST"]
    executable_reference: str = Field(min_length=1, max_length=500)
    working_directory: str = Field(min_length=1, max_length=500)
    approved_command_templates: list[str] = Field(min_length=1, max_length=20)
    approved_test_roots: list[str] = Field(min_length=1, max_length=30)
    allowed_source_roots: list[str] = Field(min_length=1, max_length=30)
    protected_paths: list[str] = Field(default_factory=list, max_length=100)
    environment_config: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: int = Field(default=60, ge=1, le=600)
    output_limit_bytes: int = Field(default=65536, ge=1024, le=65536)

    @field_validator("approved_command_templates")
    @classmethod
    def safe_templates(cls, values: list[str]) -> list[str]:
        if any(any(token in value for token in (";", "&&", "||", ">", "<", "`", "$(")) for value in values):
            raise ValueError("command templates may not contain shell composition")
        if any("{selector}" not in value for value in values):
            raise ValueError("command templates must contain the trusted selector placeholder")
        return values

    @field_validator("environment_config")
    @classmethod
    def no_secrets(cls, value: dict[str, str]) -> dict[str, str]:
        encoded = json.dumps(value).lower()
        if any(word in encoded for word in ("password", "secret", "token", "credential", "api_key", "authorization")):
            raise ValueError("execution environment cannot contain credentials")
        return value

    @model_validator(mode="after")
    def safe_roots(self):
        roots = self.approved_test_roots + self.allowed_source_roots + self.protected_paths
        if any(root.startswith(("/", "\\")) or ":" in root or ".." in root.split("/") or ".." in root.split("\\") for root in roots):
            raise ValueError("execution roots must be managed relative paths")
        return self
