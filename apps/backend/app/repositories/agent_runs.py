"""Queries scoped to one execution and its ticket's approved requirements."""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.common import serialize
from app.models import (
    AgentRun,
    Organization,
    Project,
    ProjectExecutionProfile,
    ProjectRepository,
    Requirement,
    Tenant,
    TestCase,
    TicketMessage,
)


def context(db: Session, job):
    ticket = job.ticket
    tenant = db.get(Tenant, ticket.tenant_id)
    project_id = job.project_id or ticket.project_id
    project = db.get(Project, project_id) if project_id else None
    organization = db.get(Organization, project.organization_id) if project else None
    repository = db.get(ProjectRepository, job.repository_id) if job.repository_id else None
    profile = db.get(ProjectExecutionProfile, job.execution_profile_id) if job.execution_profile_id else None
    if project:
        applicable = or_(
            (Requirement.scope == "PROJECT") & (Requirement.project_id == project.id),
            (Requirement.scope == "ORGANIZATION") & (Requirement.organization_id == project.organization_id),
            (Requirement.scope.in_(["CUSTOMER", "TENANT"])) & (Requirement.tenant_id == ticket.tenant_id),
            (Requirement.scope == "GLOBAL") & Requirement.tenant_id.is_(None),
        )
        applicable = applicable & or_(Requirement.project_id.is_(None), Requirement.project_id == project.id) & or_(
            Requirement.organization_id.is_(None), Requirement.organization_id == project.organization_id
        )
    else:
        applicable = or_(Requirement.tenant_id == ticket.tenant_id, (Requirement.scope == "GLOBAL") & Requirement.tenant_id.is_(None))
    requirements = db.scalars(select(Requirement).where(Requirement.status == "ACTIVE", applicable).order_by(Requirement.requirement_key)).all() if tenant and tenant.status == "ACTIVE" else []
    tests = db.scalars(select(TestCase).where(
        TestCase.status == "ACTIVE", TestCase.requirement_id.in_([r.id for r in requirements])
    ).order_by(TestCase.test_case_key)).all() if requirements else []
    messages = db.scalars(select(TicketMessage).where(
        TicketMessage.ticket_id == ticket.id, TicketMessage.visibility == "PUBLIC"
    ).order_by(TicketMessage.created_at)).all()
    return {
        "job": {"id": str(job.id), "job_type": job.job_type, "attempt_count": job.attempt_count, "organization_id": str(job.organization_id) if job.organization_id else None, "project_id": str(job.project_id) if job.project_id else None, "repository_id": str(job.repository_id) if job.repository_id else None, "execution_profile_id": str(job.execution_profile_id) if job.execution_profile_id else None},
        "organization": {"id": str(organization.id), "name": organization.name, "slug": organization.slug} if organization else None,
        "project": {"id": str(project.id), "project_code": project.project_code, "name": project.name, "execution_policy": project.execution_policy, "default_branch": project.default_branch} if project else None,
        "repository": {"id": str(repository.id), "repository_name": repository.repository_name, "repository_url": repository.repository_url if repository.provider == "GITHUB" else None, "provider": repository.provider, "workspace_reference": repository.workspace_reference, "default_branch": repository.default_branch, "technology_stack": repository.technology_stack, "status": repository.status} if repository else None,
        "execution_profile": {"id": str(profile.id), "profile_version": profile.profile_version, "runner_type": profile.runner_type, "executable_reference": profile.executable_reference, "working_directory": profile.working_directory, "approved_command_templates": profile.approved_command_templates, "approved_test_roots": profile.approved_test_roots, "allowed_source_roots": profile.allowed_source_roots, "protected_paths": profile.protected_paths, "timeout_seconds": profile.timeout_seconds, "output_limit_bytes": profile.output_limit_bytes, "status": profile.status} if profile else None,
        "ticket": {key: serialize(ticket)[key] for key in (
            "id", "ticket_number", "tenant_id", "title", "description", "affected_module",
            "category", "classification", "priority", "status", "expected_behavior",
            "actual_behavior", "reproduction_steps", "affected_version")},
        "messages": [{key: serialize(m)[key] for key in ("id", "message", "message_type", "author_type", "created_at")}
                     for m in messages],
        "requirements": [{key: serialize(r)[key] for key in (
            "id", "requirement_key", "version", "scope", "tenant_id", "title", "description", "module",
            "business_rule", "expected_behavior", "acceptance_criteria", "priority")}
                         for r in requirements],
        "test_cases": [{key: serialize(t)[key] for key in (
            "id", "requirement_id", "test_case_key", "version", "title", "description", "test_type",
            "test_steps", "expected_result", "test_file_path", "test_function_name", "is_protected")}
                       for t in tests],
    }


def latest(db, job_id):
    return db.scalar(select(AgentRun).where(AgentRun.job_id == job_id).order_by(AgentRun.run_number.desc()))
