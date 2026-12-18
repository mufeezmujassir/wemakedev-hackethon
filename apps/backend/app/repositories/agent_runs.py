"""Queries scoped to one execution and its ticket's approved requirements."""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.common import serialize
from app.models import AgentRun, Requirement, Tenant, TestCase, TicketMessage


def context(db: Session, job):
    ticket = job.ticket
    tenant = db.get(Tenant, ticket.tenant_id)
    requirements = db.scalars(select(Requirement).where(
        Requirement.status == "ACTIVE",
        or_(Requirement.tenant_id == ticket.tenant_id,
            (Requirement.scope == "GLOBAL") & (Requirement.tenant_id.is_(None))),
    ).order_by(Requirement.requirement_key)).all() if tenant and tenant.status == "ACTIVE" else []
    tests = db.scalars(select(TestCase).where(
        TestCase.status == "ACTIVE", TestCase.requirement_id.in_([r.id for r in requirements])
    ).order_by(TestCase.test_case_key)).all() if requirements else []
    messages = db.scalars(select(TicketMessage).where(
        TicketMessage.ticket_id == ticket.id, TicketMessage.visibility == "PUBLIC"
    ).order_by(TicketMessage.created_at)).all()
    return {
        "job": {"id": str(job.id), "job_type": job.job_type, "attempt_count": job.attempt_count},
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
