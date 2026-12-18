"""Organization, project, repository, and execution-profile ownership models."""
from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.entities import (
    Base,
    ExecutionPolicy,
    OrganizationStatus,
    ProfileStatus,
    ProjectStatus,
    RepositoryProvider,
    RepositoryStatus,
    RunnerType,
    TimestampMixin,
)


class Organization(TimestampMixin, Base):
    __tablename__ = "organizations"
    __table_args__ = (UniqueConstraint("slug", name="uq_organizations_slug"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(OrganizationStatus, nullable=False, default="ACTIVE", server_default="ACTIVE")
    memberships: Mapped[list[OrganizationMembership]] = relationship(back_populates="organization")
    projects: Mapped[list[Project]] = relationship(back_populates="organization")


class OrganizationMembership(TimestampMixin, Base):
    __tablename__ = "organization_memberships"
    __table_args__ = (UniqueConstraint("organization_id", "user_id", name="uq_org_memberships_org_user"), Index("ix_org_memberships_user_status", "user_id", "status"))

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    role: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE", server_default="ACTIVE")
    organization: Mapped[Organization] = relationship(back_populates="memberships")


class Project(TimestampMixin, Base):
    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("organization_id", "project_code", name="uq_projects_org_code"), Index("ix_projects_org_status", "organization_id", "status"))

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    project_code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(ProjectStatus, nullable=False, default="ACTIVE", server_default="ACTIVE")
    execution_policy: Mapped[str] = mapped_column(ExecutionPolicy, nullable=False, default="BUG_FIX_ONLY", server_default="BUG_FIX_ONLY")
    default_branch: Mapped[str] = mapped_column(String(150), nullable=False, default="main", server_default="main")
    organization: Mapped[Organization] = relationship(back_populates="projects")
    repositories: Mapped[list[ProjectRepository]] = relationship(back_populates="project")
    memberships: Mapped[list[ProjectMembership]] = relationship(back_populates="project")
    customers: Mapped[list[ProjectCustomer]] = relationship(back_populates="project")
    profiles: Mapped[list[ProjectExecutionProfile]] = relationship(back_populates="project")


class ProjectMembership(TimestampMixin, Base):
    __tablename__ = "project_memberships"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_memberships_project_user"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    project_role: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE", server_default="ACTIVE")
    project: Mapped[Project] = relationship(back_populates="memberships")


class ProjectCustomer(TimestampMixin, Base):
    __tablename__ = "project_customers"
    __table_args__ = (UniqueConstraint("project_id", "customer_tenant_id", name="uq_project_customers_project_tenant"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    customer_tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE", server_default="ACTIVE")
    project: Mapped[Project] = relationship(back_populates="customers")


class ProjectRepository(TimestampMixin, Base):
    __tablename__ = "project_repositories"
    __table_args__ = (UniqueConstraint("project_id", "repository_name", name="uq_project_repositories_project_name"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    repository_name: Mapped[str] = mapped_column(String(150), nullable=False)
    provider: Mapped[str] = mapped_column(RepositoryProvider, nullable=False)
    repository_url: Mapped[str | None] = mapped_column(String(500))
    workspace_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    default_branch: Mapped[str] = mapped_column(String(150), nullable=False, default="main", server_default="main")
    technology_stack: Mapped[list] = mapped_column(JSON(none_as_null=True), nullable=False, default=list)
    credential_reference: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(RepositoryStatus, nullable=False, default="ACTIVE", server_default="ACTIVE")
    project: Mapped[Project] = relationship(back_populates="repositories")


class ProjectExecutionProfile(TimestampMixin, Base):
    __tablename__ = "project_execution_profiles"
    __table_args__ = (UniqueConstraint("project_id", "repository_id", "profile_version", name="uq_project_profiles_version"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    repository_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("project_repositories.id", ondelete="RESTRICT"), nullable=False)
    profile_version: Mapped[int] = mapped_column(Integer, nullable=False)
    runner_type: Mapped[str] = mapped_column(RunnerType, nullable=False)
    executable_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    working_directory: Mapped[str] = mapped_column(String(500), nullable=False)
    approved_command_templates: Mapped[list] = mapped_column(JSON(none_as_null=True), nullable=False)
    approved_test_roots: Mapped[list] = mapped_column(JSON(none_as_null=True), nullable=False)
    allowed_source_roots: Mapped[list] = mapped_column(JSON(none_as_null=True), nullable=False)
    protected_paths: Mapped[list] = mapped_column(JSON(none_as_null=True), nullable=False)
    environment_config: Mapped[dict] = mapped_column(JSON(none_as_null=True), nullable=False, default=dict)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60, server_default="60")
    output_limit_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=65536, server_default="65536")
    approved_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(ProfileStatus, nullable=False, default="DRAFT", server_default="DRAFT")
    project: Mapped[Project] = relationship(back_populates="profiles")
