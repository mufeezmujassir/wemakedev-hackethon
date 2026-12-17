from sqlalchemy import func, select

from app.models import AgentJob, Requirement, Tenant, TestCase, Ticket, User
from app.seed.seed import seed_database
from app.models.entities import TestCase as TestCaseModel

def counts(db):
    return tuple(db.scalar(select(func.count()).select_from(model)) for model in
                 (Tenant, User, Requirement, TestCase, Ticket, AgentJob))


def test_seed_is_idempotent_and_pending(db):
    first = seed_database("private-test-password-123", session=db)
    assert first == {"tenants": 3, "users": 5, "requirements": 10,
                     "test_cases": 10, "tickets": 6, "pending_jobs": 6}
    assert counts(db) == (3, 5, 10, 10, 6, 6)
    db.commit()
    second = seed_database("private-test-password-123", session=db)
    assert second == first
    assert counts(db) == (3, 5, 10, 10, 6, 6)
    assert all(job.status == "PENDING" for job in db.scalars(select(AgentJob)))
    assert all(ticket.classification == "UNCLASSIFIED" for ticket in db.scalars(select(Ticket)))
    assert {item.slug for item in db.scalars(select(Tenant))} == {"retail-a", "wholesale-b", "supermarket-c"}
