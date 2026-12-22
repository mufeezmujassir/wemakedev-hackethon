"""Organization/project authorization and trusted execution-profile resolution."""
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models import (
    OrganizationMembership,
    Project,
    ProjectCustomer,
    ProjectExecutionProfile,
    ProjectMembership,
    ProjectRepository,
    User,
)


def organization_member(db: Session, organization_id: UUID, user: User, roles: set[str] | None = None) -> OrganizationMembership:
    membership = db.scalar(select(OrganizationMembership).where(
        OrganizationMembership.organization_id == organization_id,
        OrganizationMembership.user_id == user.id,
        OrganizationMembership.status == "ACTIVE",
    ))
    if membership is None or (roles and membership.role not in roles):
        raise DomainError("FORBIDDEN", "Organization access required", 403)
    return membership


def project_access(db: Session, project_id: UUID, user: User, *, write: bool = False) -> Project:
    project = db.get(Project, project_id)
    if project is None or project.status != "ACTIVE":
        raise DomainError("NOT_FOUND", "Project not found", 404)
    if user.role == "CUSTOMER":
        associated = db.scalar(select(ProjectCustomer).where(
            ProjectCustomer.project_id == project.id,
            ProjectCustomer.customer_tenant_id == user.tenant_id,
            ProjectCustomer.status == "ACTIVE",
        ))
        if associated is None or write:
            raise DomainError("FORBIDDEN", "Customer project access is read-only", 403)
        return project
    membership = db.scalar(select(OrganizationMembership).where(
        OrganizationMembership.organization_id == project.organization_id,
        OrganizationMembership.user_id == user.id,
        OrganizationMembership.status == "ACTIVE",
    ))
    project_membership = db.scalar(select(ProjectMembership).where(
        ProjectMembership.project_id == project.id,
        ProjectMembership.user_id == user.id,
        ProjectMembership.status == "ACTIVE",
    ))
    if membership is None or (write and membership.role not in {"ORGANIZATION_ADMIN", "PROJECT_MANAGER", "REQUIREMENT_APPROVER"} and project_membership is None):
        raise DomainError("FORBIDDEN", "Project access required", 403)
    if not write and project_membership is None and membership.role not in {"ORGANIZATION_ADMIN", "PROJECT_MANAGER", "REQUIREMENT_APPROVER", "QA_ENGINEER", "DEVELOPER", "SUPPORT_AGENT"}:
        raise DomainError("FORBIDDEN", "Project access required", 403)
    return project


def visible_project_scope(column, user: User):
    """Keep legacy records available while scoping project-owned review data."""
    projects = select(Project.id).where(Project.status == "ACTIVE")
    if user.role == "CUSTOMER":
        projects = projects.join(ProjectCustomer).where(
            ProjectCustomer.customer_tenant_id == user.tenant_id, ProjectCustomer.status == "ACTIVE"
        )
    else:
        projects = projects.join(OrganizationMembership, OrganizationMembership.organization_id == Project.organization_id).where(
            OrganizationMembership.user_id == user.id, OrganizationMembership.status == "ACTIVE",
            OrganizationMembership.role != "CUSTOMER",
        )
    return or_(column.is_(None), column.in_(projects))


def project_context(db: Session, project_id: UUID):
    project = db.get(Project, project_id)
    if project is None or project.status != "ACTIVE":
        raise DomainError("UNAUTHORIZED_PROJECT", "Project is not active", 409)
    repository = db.scalar(select(ProjectRepository).where(
        ProjectRepository.project_id == project.id, ProjectRepository.status == "ACTIVE",
    ).order_by(ProjectRepository.created_at))
    profile = db.scalar(select(ProjectExecutionProfile).where(
        ProjectExecutionProfile.project_id == project.id,
        ProjectExecutionProfile.status == "ACTIVE",
    ).order_by(ProjectExecutionProfile.profile_version.desc()))
    if repository is None or profile is None or profile.repository_id != repository.id:
        raise DomainError("REPOSITORY_ACCESS_BLOCKED", "Active repository execution profile is required", 409)
    return project, repository, profile


def resolve_ticket_project(db: Session, tenant_id: UUID, project_id: UUID | None, user: User | None = None):
    if project_id is not None:
        project = db.get(Project, project_id)
        if user is not None and user.role != "CUSTOMER":
            project_access(db, project_id, user)
        if project is None or project.status != "ACTIVE":
            raise DomainError("UNAUTHORIZED_PROJECT", "Project is not active", 409)
        association = db.scalar(select(ProjectCustomer).where(
            ProjectCustomer.project_id == project.id,
            ProjectCustomer.customer_tenant_id == tenant_id,
            ProjectCustomer.status == "ACTIVE",
        ))
        if association is None:
            raise DomainError("UNAUTHORIZED_PROJECT", "Customer is not associated with this project", 403)
    else:
        projects = db.scalars(select(Project).join(ProjectCustomer).where(
            ProjectCustomer.customer_tenant_id == tenant_id,
            ProjectCustomer.status == "ACTIVE", Project.status == "ACTIVE",
        )).all()
        if len(projects) > 1:
            raise DomainError("PROJECT_REQUIRED", "Project identity is required for this customer", 400)
        project = projects[0] if projects else None
    if project is None:
        return None
    return project_context(db, project.id)
