"""Organization and project administration routes with ownership checks."""
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import listing, ok, page_params
from app.api.dependencies import current_user
from app.core.database import get_db
from app.core.exceptions import DomainError
from app.models import (
    Organization,
    OrganizationMembership,
    Project,
    ProjectCustomer,
    ProjectExecutionProfile,
    ProjectMembership,
    ProjectRepository,
    Tenant,
    User,
)
from app.schemas.commercial import (
    ExecutionProfileCreate,
    MembershipCreate,
    OrganizationCreate,
    ProjectCreate,
    ProjectCustomerCreate,
    RepositoryCreate,
)
from app.services.commercial import organization_member, project_access

router = APIRouter(prefix="/organizations", tags=["commercial"])


def platform_admin(user: User):
    if user.role != "ADMIN":
        raise DomainError("FORBIDDEN", "Platform administrator access required", 403)


@router.post("", status_code=201)
def create_organization(data: OrganizationCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    platform_admin(user)
    organization = Organization(name=data.name, slug=data.slug)
    db.add(organization)
    db.flush()
    db.add(OrganizationMembership(organization_id=organization.id, user_id=user.id, role="ORGANIZATION_ADMIN", status="ACTIVE"))
    db.commit()
    db.refresh(organization)
    return ok(organization)


@router.get("")
def list_organizations(p: tuple = Depends(page_params), user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role == "ADMIN":
        stmt = select(Organization).order_by(Organization.name)
    else:
        stmt = select(Organization).join(OrganizationMembership).where(OrganizationMembership.user_id == user.id, OrganizationMembership.status == "ACTIVE").order_by(Organization.name)
    return listing(db, stmt, Organization, *p)


@router.get("/{organization_id}/members")
def list_members(organization_id: UUID, p: tuple = Depends(page_params), user: User = Depends(current_user), db: Session = Depends(get_db)):
    organization_member(db, organization_id, user)
    stmt = select(OrganizationMembership).where(OrganizationMembership.organization_id == organization_id).order_by(OrganizationMembership.created_at.desc())
    return listing(db, stmt, OrganizationMembership, *p)


@router.post("/{organization_id}/members", status_code=201)
def add_member(organization_id: UUID, data: MembershipCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    organization_member(db, organization_id, user, {"ORGANIZATION_ADMIN"})
    if db.get(User, data.user_id) is None:
        raise DomainError("NOT_FOUND", "User not found", 404)
    membership = OrganizationMembership(organization_id=organization_id, user_id=data.user_id, role=data.role, status="ACTIVE")
    db.add(membership)
    db.commit()
    return ok(membership)


@router.post("/{organization_id}/projects", status_code=201)
def create_project(organization_id: UUID, data: ProjectCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    organization_member(db, organization_id, user, {"ORGANIZATION_ADMIN"})
    if data.organization_id != organization_id:
        raise DomainError("INVALID_SCOPE", "Project organization does not match route", 400)
    project = Project(**data.model_dump())
    db.add(project)
    db.commit()
    db.refresh(project)
    return ok(project)


@router.get("/{organization_id}/projects")
def list_projects(organization_id: UUID, p: tuple = Depends(page_params), user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role == "CUSTOMER":
        stmt = select(Project).join(ProjectCustomer).where(Project.organization_id == organization_id, ProjectCustomer.customer_tenant_id == user.tenant_id, ProjectCustomer.status == "ACTIVE")
    else:
        organization_member(db, organization_id, user)
        stmt = select(Project).where(Project.organization_id == organization_id)
    return listing(db, stmt.order_by(Project.name), Project, *p)


@router.get("/projects/{project_id}/repositories")
def list_repositories(project_id: UUID, p: tuple = Depends(page_params), user: User = Depends(current_user), db: Session = Depends(get_db)):
    project_access(db, project_id, user)
    return listing(db, select(ProjectRepository).where(ProjectRepository.project_id == project_id).order_by(ProjectRepository.repository_name), ProjectRepository, *p)


@router.get("/projects/{project_id}/members")
def list_project_members(project_id: UUID, p: tuple = Depends(page_params), user: User = Depends(current_user), db: Session = Depends(get_db)):
    project_access(db, project_id, user)
    return listing(db, select(ProjectMembership).where(ProjectMembership.project_id == project_id).order_by(ProjectMembership.created_at.desc()), ProjectMembership, *p)


@router.get("/projects/{project_id}/customers")
def list_project_customers(project_id: UUID, p: tuple = Depends(page_params), user: User = Depends(current_user), db: Session = Depends(get_db)):
    project_access(db, project_id, user)
    stmt = select(ProjectCustomer).where(ProjectCustomer.project_id == project_id)
    if user.role == "CUSTOMER":
        stmt = stmt.where(ProjectCustomer.customer_tenant_id == user.tenant_id)
    result = listing(db, stmt.order_by(ProjectCustomer.created_at.desc()), ProjectCustomer, *p)
    for row in result["data"]:
        row["customer_name"] = db.get(Tenant, UUID(row["customer_tenant_id"])).name
    return result


@router.post("/projects/{project_id}/customers", status_code=201)
def add_customer(project_id: UUID, data: ProjectCustomerCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project = project_access(db, project_id, user, write=True)
    if db.get(Tenant, data.customer_tenant_id) is None:
        raise DomainError("NOT_FOUND", "Customer tenant not found", 404)
    association = ProjectCustomer(project_id=project.id, customer_tenant_id=data.customer_tenant_id, status="ACTIVE")
    db.add(association)
    db.commit()
    return ok(association)


@router.post("/projects/{project_id}/members", status_code=201)
def add_project_member(project_id: UUID, data: MembershipCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project_access(db, project_id, user, write=True)
    if db.get(User, data.user_id) is None:
        raise DomainError("NOT_FOUND", "User not found", 404)
    membership = ProjectMembership(project_id=project_id, user_id=data.user_id, project_role=data.role, status="ACTIVE")
    db.add(membership)
    db.commit()
    return ok(membership)


@router.post("/projects/{project_id}/repositories", status_code=201)
def register_repository(project_id: UUID, data: RepositoryCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project = project_access(db, project_id, user, write=True)
    organization_member(db, project.organization_id, user, {"ORGANIZATION_ADMIN"})
    repository = ProjectRepository(project_id=project_id, **data.model_dump())
    db.add(repository)
    db.commit()
    db.refresh(repository)
    return ok(repository)


@router.post("/projects/{project_id}/execution-profiles", status_code=201)
def register_profile(project_id: UUID, data: ExecutionProfileCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project = project_access(db, project_id, user, write=True)
    organization_member(db, project.organization_id, user, {"ORGANIZATION_ADMIN"})
    repository = db.get(ProjectRepository, data.repository_id)
    if repository is None or repository.project_id != project_id or repository.status != "ACTIVE":
        raise DomainError("REPOSITORY_ACCESS_BLOCKED", "Repository is not registered for this project", 409)
    previous = db.scalar(select(ProjectExecutionProfile.profile_version).where(ProjectExecutionProfile.project_id == project_id, ProjectExecutionProfile.repository_id == data.repository_id).order_by(ProjectExecutionProfile.profile_version.desc()))
    profile = ProjectExecutionProfile(project_id=project_id, profile_version=(previous or 0) + 1, approved_by=user.id, status="ACTIVE", **data.model_dump())
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return ok(profile)


@router.get("/projects/{project_id}")
def project_detail(project_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(project_access(db, project_id, user))
