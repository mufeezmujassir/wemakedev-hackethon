"""Idempotently populate a database with synthetic PromiseGate demo records."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import (
    AgentJob,
    Organization,
    OrganizationMembership,
    Project,
    ProjectCustomer,
    ProjectExecutionProfile,
    ProjectMembership,
    ProjectRepository,
    Requirement,
    Tenant,
    TestCase,
    Ticket,
    User,
)

_TENANTS = (
    ("retail-a", "Retail A", "Retail", {"negative_stock_prohibited": True, "automatic_order_approval": True}),
    ("wholesale-b", "Wholesale B", "Wholesale distribution", {"authorized_negative_stock_backorders_permitted": True, "automatic_order_approval": True}),
    ("supermarket-c", "Supermarket C", "Supermarket", {"manager_only_stock_overrides": True, "manager_order_approval_required": True}),
)

_USERS = (
    ("retail-a", "retail.customer@retail-a.example.com", "Retail Customer", "CUSTOMER"),
    ("wholesale-b", "wholesale.customer@wholesale-b.example.com", "Wholesale Customer", "CUSTOMER"),
    ("supermarket-c", "supermarket.manager@supermarket-c.example.com", "Supermarket Manager", "CUSTOMER"),
    (None, "qa@promisegate.example.com", "Synthetic QA Engineer", "QA_ENGINEER"),
    (None, "admin@promisegate.example.com", "Synthetic Administrator", "ADMIN"),
)

# (key, optional tenant slug, title, description, module, business rule,
# expected behavior, acceptance criteria)
_REQUIREMENTS = (
    ("PG-R001", "retail-a", "Prevent negative inventory", "Retail inventory must never become negative.", "Inventory", "Inventory cannot become negative.", "Any operation that would reduce stock below zero is rejected without changing stock.", ["A sale that would make inventory negative is rejected.", "Rejected sales leave inventory unchanged."]),
    ("PG-R002", "retail-a", "Automatically approve valid orders", "Valid Retail A orders should be approved automatically.", "Orders", "Valid orders are approved automatically.", "A valid order transitions to approved without manual intervention.", ["A valid order is automatically approved.", "An invalid order is not automatically approved."]),
    ("PG-R003", "wholesale-b", "Permit authorized backorders", "Authorized Wholesale B staff can create backorders.", "Orders", "Authorized staff can create backorders.", "Authorized staff can place a backorder for an unavailable item.", ["An authorized user can create a backorder.", "An unauthorized user cannot create a backorder."]),
    ("PG-R004", "wholesale-b", "Automatically approve valid orders", "Valid Wholesale B orders should be approved automatically.", "Orders", "Valid orders are approved automatically.", "A valid order transitions to approved without manual intervention.", ["A valid order is automatically approved.", "An invalid order is not automatically approved."]),
    ("PG-R005", "supermarket-c", "Restrict stock overrides to managers", "Only Supermarket C managers may override stock restrictions.", "Inventory", "Only managers can override stock restrictions.", "A manager can perform a permitted override; other users are denied.", ["A manager can override a stock restriction.", "A non-manager cannot override a stock restriction."]),
    ("PG-R006", "supermarket-c", "Require manager order approval", "Supermarket C orders require manager approval.", "Orders", "Orders require manager approval.", "An order remains pending until a manager approves it.", ["A submitted order is pending approval.", "Only manager approval advances the order from pending."]),
    ("PG-R007", None, "Invoice totals match line items", "Invoice totals must equal the calculated sum of line-item totals.", "Invoicing", "Invoice totals match calculated line-item totals.", "The invoice total equals the sum of its calculated line-item totals.", ["The invoice total equals the sum of all line-item totals.", "Rounding follows the configured currency precision."]),
    ("PG-R008", None, "Isolate customer records", "Users cannot access another customer's records.", "Authorization", "Users cannot access another customer's records.", "Access to records outside the authenticated customer's scope is denied.", ["A customer can access their own records.", "A customer cannot read another customer's records."]),
    ("PG-R009", None, "Reject unauthorized invoice deletion", "Invoice deletion is rejected for unauthorized users.", "Invoicing", "Unauthorized invoice deletion is rejected.", "An unauthorized deletion attempt is denied and the invoice remains unchanged.", ["An unauthorized user receives a denial when attempting deletion.", "The invoice remains available after the denied attempt."]),
    ("PG-R010", None, "Do not deduct stock for rejected orders", "Rejected orders must not deduct inventory.", "Inventory", "Rejected orders must not deduct inventory.", "Rejecting an order leaves all affected inventory quantities unchanged.", ["Submitting a rejected order does not reduce stock.", "A retry of the rejection does not change stock."]),
)

# ticket_number, tenant slug, title, description
_TICKETS = (
    ("PG-DEMO-001", "wholesale-b", "Backorder incorrectly rejected", "A Wholesale B customer reports that an order with an unavailable item was rejected instead of being accepted as an authorized backorder."),
    ("PG-DEMO-002", "retail-a", "Invoice total appears incorrect", "A Retail A customer reports that the invoice total appears inconsistent with the displayed line items."),
    ("PG-DEMO-003", "supermarket-c", "Manager stock override not working", "A Supermarket C manager reports that the stock override action is not working for a product."),
    ("PG-DEMO-004", "retail-a", "Negative inventory reported", "A Retail A customer reports inventory for a product has become negative."),
    ("PG-DEMO-005", "wholesale-b", "Request for a new export format", "A Wholesale B customer requests a new format for exporting order data."),
    ("PG-DEMO-006", "supermarket-c", "Unclear order issue", "A Supermarket C customer reports an order issue without enough detail to determine what happened."),
)


def _get_or_create(session: Session, model: type, criteria: dict, values: dict):
    instance = session.scalar(select(model).filter_by(**criteria))
    if instance is None:
        instance = model(**criteria, **values)
        session.add(instance)
        session.flush()
    return instance


def seed_database(password: str, *, session: Session | None = None) -> dict[str, int]:
    """Insert synthetic fixtures once, preserving records on subsequent runs.

    Natural keys are tenant slug, user email, requirement/test key and version,
    ticket number, and job idempotency key. This function never creates or
    migrates a schema; a caller-provided session supports isolated tests.
    """
    if not password:
        raise ValueError("A non-empty seed password is required")
    owns_session = session is None
    db = session or SessionLocal()
    try:
        with db.begin():
            password_hash = hash_password(password)
            tenants = {
                slug: _get_or_create(db, Tenant, {"slug": slug}, {
                    "name": name, "industry": industry,
                    "configuration": configuration,
                    "description": f"Synthetic {industry} customer tenant.",
                })
                for slug, name, industry, configuration in _TENANTS
            }
            users_by_email = {}
            customers_by_tenant = {}
            for slug, email, full_name, role in _USERS:
                user = _get_or_create(db, User, {"email": email}, {
                    "tenant_id": tenants[slug].id if slug else None,
                    "full_name": full_name, "password_hash": password_hash,
                    "role": role, "status": "ACTIVE", "email_verified": True,
                })
                user.password_hash = password_hash
                user.status = "ACTIVE"
                user.email_verified = True
                users_by_email[email] = user
                if slug:
                    customers_by_tenant[slug] = user
            admin_id = users_by_email["admin@promisegate.example.com"].id
            qa_id = users_by_email["qa@promisegate.example.com"].id
            organization = _get_or_create(db, Organization, {"slug": "code-build-labs"}, {"name": "Code Build Labs", "status": "ACTIVE"})
            project = _get_or_create(db, Project, {"organization_id": organization.id, "project_code": "MINIERP"}, {"name": "MiniERP", "description": "Synthetic demonstration project.", "status": "ACTIVE", "execution_policy": "BUG_FIX_ONLY", "default_branch": "main"})
            repository = _get_or_create(db, ProjectRepository, {"project_id": project.id, "repository_name": "minierp-local"}, {"provider": "LOCAL_WORKSPACE", "workspace_reference": "examples/MiniERP", "default_branch": "main", "technology_stack": ["Python", "FastAPI", "SQLite"], "status": "ACTIVE"})
            profile = _get_or_create(db, ProjectExecutionProfile, {"project_id": project.id, "repository_id": repository.id, "profile_version": 1}, {"runner_type": "PYTEST", "executable_reference": ".venv/Scripts/python.exe", "working_directory": "examples/MiniERP", "approved_command_templates": ["pytest {selector} -q --maxfail=1"], "approved_test_roots": ["tests"], "allowed_source_roots": ["app"], "protected_paths": [".env", ".git", "data"], "environment_config": {}, "timeout_seconds": 60, "output_limit_bytes": 65536, "approved_by": admin_id, "status": "ACTIVE"})
            for user in users_by_email.values():
                role = "ORGANIZATION_ADMIN" if user.role == "ADMIN" else "QA_ENGINEER" if user.role == "QA_ENGINEER" else "CUSTOMER"
                _get_or_create(db, OrganizationMembership, {"organization_id": organization.id, "user_id": user.id}, {"role": role, "status": "ACTIVE"})
            for user_id, role in ((admin_id, "PROJECT_MANAGER"), (qa_id, "QA_ENGINEER")):
                _get_or_create(db, ProjectMembership, {"project_id": project.id, "user_id": user_id}, {"project_role": role, "status": "ACTIVE"})

            billing_project = _get_or_create(db, Project, {"organization_id": organization.id, "project_code": "NODEBILLING"}, {"name": "Node Billing", "description": "Independent synthetic Node.js billing project.", "status": "ACTIVE", "execution_policy": "BUG_FIX_ONLY", "default_branch": "main"})
            billing_repository = _get_or_create(db, ProjectRepository, {"project_id": billing_project.id, "repository_name": "node-billing-local"}, {"provider": "LOCAL_WORKSPACE", "workspace_reference": "examples/NodeBilling", "default_branch": "main", "technology_stack": ["Node.js"], "status": "ACTIVE"})
            _get_or_create(db, ProjectExecutionProfile, {"project_id": billing_project.id, "repository_id": billing_repository.id, "profile_version": 1}, {"runner_type": "NPM_TEST", "executable_reference": "node", "working_directory": "examples/NodeBilling", "approved_command_templates": ["node --test {selector}"], "approved_test_roots": ["tests"], "allowed_source_roots": ["src"], "protected_paths": [".env", ".git", "node_modules"], "environment_config": {}, "timeout_seconds": 60, "output_limit_bytes": 65536, "approved_by": admin_id, "status": "ACTIVE"})
            billing_requirement = _get_or_create(db, Requirement, {"requirement_key": "NODEBILLING-HISTORICAL-PRICE", "version": 1}, {"tenant_id": None, "organization_id": organization.id, "project_id": billing_project.id, "scope": "PROJECT", "title": "Historical invoice price", "description": "Invoice totals use the price recorded on each invoice line.", "module": "billing", "business_rule": "Use historical line price and quantity.", "expected_behavior": "A line with quantity two and unit price ten contributes twenty even if the current catalog price is twelve.", "acceptance_criteria": ["Historical line price is used."], "priority": "HIGH", "status": "ACTIVE", "source_type": "ADMIN_DEFINED", "source_reference": "synthetic-seed:node-billing", "created_by": admin_id, "approved_by": admin_id, "approval_notes": "Approved synthetic project requirement.", "approved_at": datetime.now(UTC), "effective_from": datetime.now(UTC)})
            _get_or_create(db, TestCase, {"test_case_key": "TEST-NODEBILLING-HISTORICAL-PRICE", "version": 1}, {"requirement_id": billing_requirement.id, "title": "Verify historical invoice price", "description": "The independent Node Billing regression test.", "test_type": "BUSINESS_INVARIANT", "priority": "HIGH", "preconditions": [], "test_steps": ["Run the invoice total test."], "input_data": {}, "expected_result": {"total": 20}, "is_protected": True, "status": "ACTIVE", "created_by": qa_id, "approved_by": admin_id, "approved_at": datetime.now(UTC)})
            for tenant in tenants.values():
                _get_or_create(db, ProjectCustomer, {"project_id": project.id, "customer_tenant_id": tenant.id}, {"status": "ACTIVE"})

            requirements = {}
            for key, slug, title, description, module, business_rule, behavior, criteria in _REQUIREMENTS:
                requirement = _get_or_create(db, Requirement,
                    {"requirement_key": key, "version": 1}, {
                        "tenant_id": tenants[slug].id if slug else None,
                        "organization_id": organization.id,
                        "project_id": project.id,
                        "scope": "CUSTOMER" if slug else "ORGANIZATION",
                        "title": title, "description": description, "module": module,
                        "business_rule": business_rule, "expected_behavior": behavior,
                        "acceptance_criteria": criteria, "priority": "MEDIUM",
                        "status": "ACTIVE", "source_type": "ADMIN_DEFINED",
                        "source_reference": "synthetic-seed:customer-promise-benchmark",
                        "created_by": admin_id, "approved_by": admin_id,
                        "approval_notes": "Approved synthetic benchmark requirement.",
                        "approved_at": datetime.now(UTC), "effective_from": datetime.now(UTC),
                    })
                requirements[key] = requirement
                test_key = f"TEST-{key}"
                _get_or_create(db, TestCase,
                    {"test_case_key": test_key, "version": 1}, {
                        "requirement_id": requirement.id,
                        "title": f"Verify {title.lower()}",
                        "description": f"Synthetic acceptance test for {key}: {description}",
                        "test_type": "BUSINESS_INVARIANT", "priority": "MEDIUM",
                        "preconditions": ["Synthetic tenant and test data are available."],
                        "test_steps": [f"{index}. {step}" for index, step in enumerate(criteria, 1)],
                        "input_data": {},
                        "expected_result": {"all_acceptance_criteria_pass": True,
                                            "requirement_key": key},
                        "is_protected": True, "status": "ACTIVE",
                        "created_by": qa_id, "approved_by": admin_id,
                        "approved_at": datetime.now(UTC),
                    })

            tickets = {}
            for number, slug, title, description in _TICKETS:
                ticket = _get_or_create(db, Ticket, {"ticket_number": number}, {
                    "tenant_id": tenants[slug].id,
                    "organization_id": organization.id,
                    "project_id": project.id,
                    "created_by": customers_by_tenant[slug].id,
                    "category": "UNCLASSIFIED", "classification": "UNCLASSIFIED",
                    "status": "RECEIVED", "source": "CUSTOMER_PORTAL",
                    "title": title, "description": description,
                })
                tickets[number] = ticket
                _get_or_create(db, AgentJob, {"idempotency_key": f"seed:investigate:{number}"}, {
                    "ticket_id": ticket.id, "organization_id": organization.id, "project_id": project.id,
                    "repository_id": repository.id, "execution_profile_id": profile.id,
                    "job_type": "TICKET_INVESTIGATION",
                    "status": "PENDING", "priority": 50, "attempt_count": 0,
                    "max_attempts": 3, "progress_percentage": 0,
                })
            return {"tenants": len(tenants), "users": len(users_by_email),
                    "requirements": db.scalar(select(func.count()).select_from(Requirement)),
                    "test_cases": db.scalar(select(func.count()).select_from(TestCase)),
                    "tickets": len(tickets), "pending_jobs": len(tickets)}
    except Exception:
        db.rollback()
        raise
    finally:
        if owns_session:
            db.close()
