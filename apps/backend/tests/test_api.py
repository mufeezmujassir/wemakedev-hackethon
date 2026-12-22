from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID

from conftest import headers
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.models import AgentJob, AuditEvent, Requirement, Ticket
from app.services.workflows import now


def ticket(client, user, **extra):
    return client.post("/api/v1/tickets", json={"title": "Issue", "description": "Details", **extra}, headers=headers(user))


def test_cors_allows_credentialed_frontend_requests_without_wildcard(client):
    response = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["access-control-allow-credentials"] == "true"


def test_health_ready_and_docs(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/ready").json()["status"] == "ready"
    assert client.get("/docs").status_code == 200


def test_authentication(client, db, identities):
    _, _, customer, _, _, admin = identities
    login = client.post("/api/v1/auth/login", json={"email": customer.email.upper(), "password": "test-password-123"})
    assert login.status_code == 200
    refresh_token = login.json()["data"]["refresh_token"]
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": "invalid"}).status_code == 401
    assert "password_hash" not in client.get("/api/v1/auth/me", headers=headers(customer)).text
    assert client.post("/api/v1/auth/login", json={"email": customer.email, "password": "wrong"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
    customer.status = "SUSPENDED"
    db.commit()
    assert client.get("/api/v1/auth/me", headers=headers(customer)).status_code == 401
    assert client.get("/api/v1/internal/jobs/pending", headers={"X-Internal-Token": "wrong"}).status_code == 401
    from app.core.security import create_access_token
    expired = create_access_token(admin.id, expires_minutes=-1)
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_tenant_ticket_atomicity_and_visibility(client, db, identities, monkeypatch):
    _, b, customer, other, qa, _ = identities
    assert ticket(client, customer, tenant_id=str(b.id)).status_code == 403
    response = ticket(client, customer)
    assert response.status_code == 201, response.text
    id = response.json()["data"]["id"]
    assert db.scalar(select(func.count()).select_from(AgentJob)) == 1
    assert client.get(f"/api/v1/tickets/{id}", headers=headers(other)).status_code == 404
    assert client.get(f"/api/v1/tickets/{id}", headers=headers(customer)).status_code == 200
    assert client.patch(f"/api/v1/tickets/{id}", json={"status": "RESOLVED"}, headers=headers(qa)).status_code == 409
    assert client.post(f"/api/v1/tickets/{id}/messages", json={"message": "secret", "visibility": "INTERNAL"}, headers=headers(customer)).status_code == 403
    assert client.post(f"/api/v1/tickets/{id}/messages", json={"message": "note", "visibility": "INTERNAL"}, headers=headers(qa)).status_code == 201
    assert client.get(f"/api/v1/tickets/{id}/messages", headers=headers(customer)).json()["data"] == []
    assert client.get(f"/api/v1/tickets/{id}/messages", headers=headers(qa)).json()["pagination"]["total"] == 1
    assert ticket(client, customer, title="").status_code == 422
    from app.services import workflows
    def fail(*args, **kwargs):
        raise RuntimeError("synthetic job insert failure")
    original = workflows.AgentJob
    monkeypatch.setattr(workflows, "AgentJob", fail)
    try:
        response = ticket(client, customer, title="Rollback")
        assert response.status_code == 500
    finally:
        monkeypatch.setattr(workflows, "AgentJob", original)
    assert db.scalar(select(func.count()).select_from(Ticket)) == 1


def requirement_data(tenant):
    return {"requirement_key": "R-1", "tenant_id": str(tenant.id), "scope": "TENANT", "title": "Promise",
            "description": "Description", "module": "Orders", "business_rule": "No negatives",
            "expected_behavior": "Reject", "acceptance_criteria": [{"given": "zero", "then": "reject"}],
            "source_type": "ADMIN_DEFINED"}


def test_requirement_versions_and_test_case(client, db, identities):
    a, _, _, other, qa, admin = identities
    data = requirement_data(a)
    first = client.post("/api/v1/requirements", json=data, headers=headers(qa))
    assert first.status_code == 201, first.text
    id = first.json()["data"]["id"]
    assert client.post(f"/api/v1/requirements/{id}/approve", json={"notes": "yes"}, headers=headers(qa)).status_code == 403
    assert client.post(f"/api/v1/requirements/{id}/approve", json={"notes": "yes"}, headers=headers(admin)).status_code == 200
    assert client.get(f"/api/v1/requirements/{id}", headers=headers(other)).status_code == 404
    revised = client.post(f"/api/v1/requirements/{id}/versions", json=data | {"business_rule": "Revised"}, headers=headers(qa))
    assert revised.status_code == 201, revised.text
    next_id = revised.json()["data"]["id"]
    assert client.post(f"/api/v1/requirements/{next_id}/approve", json={"notes": "approved"}, headers=headers(admin)).status_code == 200
    assert db.scalar(select(func.count()).select_from(Requirement).where(Requirement.status == "ACTIVE")) == 1
    assert client.get(f"/api/v1/requirements/{id}/history", headers=headers(admin)).json()["pagination"]["total"] == 2
    test = {"test_case_key": "T-1", "title": "Invariant", "test_type": "API", "test_steps": [{"request": "order"}], "expected_result": {"status": 409}}
    created = client.post(f"/api/v1/requirements/{next_id}/test-cases", json=test, headers=headers(qa))
    assert created.status_code == 201, created.text
    test_id = created.json()["data"]["id"]
    assert client.post(f"/api/v1/test-cases/{test_id}/approve", json={"notes": "yes"}, headers=headers(qa)).status_code == 403
    assert client.post(f"/api/v1/test-cases/{test_id}/approve", json={"notes": "yes"}, headers=headers(admin)).status_code == 200
    assert client.post(f"/api/v1/test-cases/{test_id}/versions", json=test, headers=headers(qa)).status_code == 201
    assert client.post(f"/api/v1/requirements/{next_id}/retire", json={"reason": "obsolete"}, headers=headers(admin)).status_code == 200
    assert db.get(Requirement, UUID(next_id)).retirement_reason == "obsolete"


def test_project_customer_isolation_and_registration(client, identities):
    a, _, customer, other, _, admin = identities
    organization = client.post("/api/v1/organizations", json={"name": "Vendor", "slug": "vendor"}, headers=headers(admin))
    assert organization.status_code == 201, organization.text
    organization_id = organization.json()["data"]["id"]
    project = client.post(f"/api/v1/organizations/{organization_id}/projects", json={
        "organization_id": organization_id, "project_code": "BILLING", "name": "Billing", "execution_policy": "BUG_FIX_ONLY"
    }, headers=headers(admin))
    assert project.status_code == 201, project.text
    project_id = project.json()["data"]["id"]
    assert client.post(f"/api/v1/organizations/projects/{project_id}/customers", json={"customer_tenant_id": str(a.id)}, headers=headers(admin)).status_code == 201
    assert client.get(f"/api/v1/organizations/{organization_id}/projects", headers=headers(customer)).json()["pagination"]["total"] == 1
    assert client.get(f"/api/v1/organizations/{organization_id}/projects", headers=headers(other)).json()["pagination"]["total"] == 0
    invalid = client.post(f"/api/v1/organizations/projects/{project_id}/repositories", json={
        "repository_name": "escape", "provider": "LOCAL_WORKSPACE", "workspace_reference": "../outside"
    }, headers=headers(admin))
    assert invalid.status_code == 422


def test_submitted_tickets_route_to_selected_github_project(client, identities, db):
    tenant, _, customer, other, _, admin = identities
    auth = headers(admin)
    org = client.post("/api/v1/organizations", json={"name": "Apps", "slug": "apps"}, headers=auth).json()["data"]["id"]
    routes = []
    for name in ("billing", "orders"):
        project = client.post(f"/api/v1/organizations/{org}/projects", json={
            "organization_id": org, "project_code": name.upper(), "name": name, "execution_policy": "BUG_FIX_ONLY"
        }, headers=auth).json()["data"]["id"]
        base = f"/api/v1/organizations/projects/{project}"
        assert client.post(f"{base}/customers", json={"customer_tenant_id": str(tenant.id)}, headers=auth).status_code == 201
        workspace = f"worktrees/{name}"
        repo = client.post(f"{base}/repositories", json={
            "repository_name": name, "provider": "GITHUB", "workspace_reference": workspace,
            "repository_url": f"https://github.com/example/{name}",
        }, headers=auth).json()["data"]["id"]
        profile = client.post(f"{base}/execution-profiles", json={
            "repository_id": repo, "runner_type": "PYTEST", "executable_reference": ".venv/Scripts/python.exe",
            "working_directory": workspace, "approved_command_templates": ["pytest {selector} -q --maxfail=1"],
            "approved_test_roots": ["tests"], "allowed_source_roots": ["src"], "protected_paths": ["tests"],
        }, headers=auth).json()["data"]["id"]
        routes.append((project, repo, profile))

    assert ticket(client, customer).status_code == 400
    for project, repo, profile in routes:
        assert ticket(client, other, project_id=project).status_code == 403
        submitted = ticket(client, customer, project_id=project)
        assert submitted.status_code == 201, submitted.text
        job = db.scalar(select(AgentJob).where(AgentJob.ticket_id == UUID(submitted.json()["data"]["id"])))
        assert (job.project_id, job.repository_id, job.execution_profile_id) == (UUID(project), UUID(repo), UUID(profile))
    worker = {"X-Internal-Token": "test-only-worker-secret-32-characters-minimum"}
    pending = client.get("/api/v1/internal/jobs/pending?submitted_only=true", headers=worker)
    assert pending.json()["pagination"]["total"] == 2
    for project, _, _ in routes:
        result = client.get("/api/v1/internal/jobs/pending", params={"submitted_only": True, "project_id": project}, headers=worker)
        assert [row["project_id"] for row in result.json()["data"]] == [project]


def test_worker_lease_and_idempotency(client, db, identities):
    _, _, customer, _, _, _ = identities
    ticket_id = ticket(client, customer).json()["data"]["id"]
    job = db.scalar(select(AgentJob).where(AgentJob.ticket_id == UUID(ticket_id)))
    worker = {"X-Internal-Token": "test-only-worker-secret-32-characters-minimum"}
    assert client.get("/api/v1/internal/jobs/pending", headers=worker).json()["pagination"]["total"] == 1
    pending = "/api/v1/internal/jobs/pending"
    assert client.get(pending, params={"job_id": str(job.id)}, headers=worker).json()["pagination"]["total"] == 1
    assert client.get(pending, params={"job_id": str(UUID(int=0))}, headers=worker).json()["pagination"]["total"] == 0
    assert client.get(pending, params={"submitted_only": True}, headers=worker).json()["pagination"]["total"] == 0
    claim = client.post(f"/api/v1/internal/jobs/{job.id}/claim", json={"worker_id": "w1"}, headers=worker)
    assert claim.status_code == 200, claim.text
    lease = claim.json()["data"]["lease_token"]
    assert client.post(f"/api/v1/internal/jobs/{job.id}/claim", json={"worker_id": "w2"}, headers=worker).status_code == 409
    endpoint = f"/api/v1/internal/jobs/{job.id}"
    assert client.post(endpoint + "/heartbeat", json={"lease_token": lease}, headers=worker).status_code == 200
    assert client.post(endpoint + "/progress", json={"lease_token": lease, "progress_percentage": 50}, headers=worker).status_code == 200
    event = {"lease_token": lease, "source_event_id": "external-1", "action": "WORKER_CHECKPOINT"}
    assert client.post(endpoint + "/events", json=event, headers=worker).status_code == 200
    assert client.post(endpoint + "/events", json=event, headers=worker).status_code == 200
    assert db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.source_event_id == "external-1")) == 1
    assert client.post(endpoint + "/complete", json={"lease_token": lease, "result_payload": {}}, headers=worker).status_code == 200
    assert client.post(endpoint + "/complete", json={"lease_token": lease}, headers=worker).status_code == 200
    assert client.post(endpoint + "/progress", json={"lease_token": lease, "progress_percentage": 100}, headers=worker).status_code == 409


def test_concurrent_claim_and_expired_reclaim(db, identities):
    from app.core.exceptions import DomainError
    from app.services.workflows import claim_job
    a, _, customer, _, _, _ = identities
    item = Ticket(ticket_number="PG-CONCURRENT", tenant_id=a.id, created_by=customer.id,
                  title="Concurrent", description="Claim test", source="API")
    db.add(item)
    db.flush()
    job = AgentJob(ticket_id=item.id, job_type="TICKET_INVESTIGATION", idempotency_key="concurrent", scheduled_at=now(), max_attempts=2)
    db.add(job)
    db.commit()
    factory = sessionmaker(db.bind, expire_on_commit=False)

    def attempt(worker):
        with factory() as session:
            try:
                return claim_job(session, job.id, worker).lease_token
            except DomainError as exc:
                return type(exc).__name__

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, ("one", "two")))
    assert sum(isinstance(value, str) for value in results) == 1
    db.expire_all()
    assert db.get(AgentJob, job.id).attempt_count == 1
    db.get(AgentJob, job.id).lease_expires_at = now() - timedelta(seconds=1)
    db.commit()
    old = next(value for value in results if not isinstance(value, str))
    new = attempt("three")
    assert new != old
    db.expire_all()
    assert db.get(AgentJob, job.id).attempt_count == 2
    assert attempt("four") == "DomainError"


def test_scope_source_and_suspended_tenant(client, db, identities):
    a, _, customer, other, qa, _ = identities
    proposal = requirement_data(a)
    invalid = proposal | {"scope": "GLOBAL"}
    assert client.post("/api/v1/requirements", json=invalid, headers=headers(qa)).status_code == 422
    foreign = ticket(client, other).json()["data"]["id"]
    invalid = proposal | {"source_ticket_id": foreign}
    assert client.post("/api/v1/requirements", json=invalid, headers=headers(qa)).status_code == 404
    a.status = "SUSPENDED"
    db.commit()
    assert ticket(client, customer).status_code == 401
    assert client.get("/api/v1/auth/me", headers=headers(customer)).status_code == 401


def test_user_admin_and_global_requirement_visibility(client, db, identities):
    a, _, customer, other, qa, admin = identities
    assert client.get("/api/v1/users", headers=headers(customer)).status_code == 403
    assert client.get("/api/v1/users", headers=headers(admin)).status_code == 200
    global_data = requirement_data(a) | {"requirement_key": "G-1", "scope": "GLOBAL", "tenant_id": None}
    item = client.post("/api/v1/requirements", json=global_data, headers=headers(qa)).json()["data"]
    assert client.post(f"/api/v1/requirements/{item['id']}/approve", json={"notes": "approved"}, headers=headers(admin)).status_code == 200
    assert client.get("/api/v1/requirements", headers=headers(other)).json()["pagination"]["total"] == 1
    assert client.get(f"/api/v1/requirements/{item['id']}", headers=headers(other)).status_code == 200


def test_tenant_and_user_administration(client, db, identities):
    a, _, _, _, _, admin = identities
    auth = headers(admin)
    assert client.post("/api/v1/tenants", json={"name": "D", "slug": "d", "configuration": {"nested": {"api_key": "bad"}}}, headers=auth).status_code == 400
    created = client.post("/api/v1/tenants", json={"name": "D", "slug": "d", "configuration": {"order_policy": "manual"}}, headers=auth)
    assert created.status_code == 201
    tenant_id = created.json()["data"]["id"]
    assert client.get("/api/v1/tenants", headers=auth).json()["pagination"]["total"] == 3
    assert client.get(f"/api/v1/tenants/{tenant_id}", headers=auth).status_code == 200
    assert client.patch(f"/api/v1/tenants/{tenant_id}", json={"status": "SUSPENDED"}, headers=auth).status_code == 200
    assert client.post("/api/v1/users", json={"full_name": "Bad", "email": "bad@example.com", "password": "long-enough-password", "role": "CUSTOMER"}, headers=auth).status_code == 400
    created = client.post("/api/v1/users", json={"full_name": "New", "email": "NEW@example.com", "password": "long-enough-password", "role": "CUSTOMER", "tenant_id": str(a.id)}, headers=auth)
    assert created.status_code == 201
    user_id = created.json()["data"]["id"]
    assert created.json()["data"]["email"] == "new@example.com"
    assert "password_hash" not in created.text
    assert client.get(f"/api/v1/users/{user_id}", headers=auth).status_code == 200
    assert client.patch(f"/api/v1/users/{user_id}/status", json={"status": "SUSPENDED"}, headers=auth).status_code == 200
    assert client.patch(f"/api/v1/users/{user_id}/role", json={"role": "QA_ENGINEER"}, headers=auth).status_code == 200
    assert client.get("/api/v1/users", headers=auth).json()["pagination"]["total"] == 5


def test_ticket_updates_test_retirement_and_worker_failure(client, db, identities):
    _, _, customer, _, qa, _ = identities
    created = ticket(client, customer)
    id = created.json()["data"]["id"]
    assert client.get("/api/v1/tickets?sort_by=unknown", headers=headers(qa)).status_code == 422
    assert client.get("/api/v1/tickets?sort_by=priority&order=asc&status=RECEIVED", headers=headers(qa)).json()["pagination"]["total"] == 1
    assert client.patch(f"/api/v1/tickets/{id}", json={"status": "TRIAGING", "assigned_to": str(qa.id)}, headers=headers(qa)).status_code == 200
    assert client.patch(f"/api/v1/tickets/{id}", json={"classification": "CONFIRMED_BUG"}, headers=headers(qa)).status_code == 409
    assert client.get(f"/api/v1/tickets/{id}/timeline", headers=headers(customer)).status_code == 200
    job = db.scalar(select(AgentJob).where(AgentJob.ticket_id == UUID(id)))
    worker = {"X-Internal-Token": "test-only-worker-secret-32-characters-minimum"}
    claimed = client.post(f"/api/v1/internal/jobs/{job.id}/claim", json={"worker_id": "w"}, headers=worker)
    lease = claimed.json()["data"]["lease_token"]
    assert client.post(f"/api/v1/internal/jobs/{job.id}/fail", json={"lease_token": lease, "error_code": "UNAVAILABLE", "error_message": "Synthetic failure"}, headers=worker).status_code == 200
    assert client.post(f"/api/v1/internal/jobs/{job.id}/heartbeat", json={"lease_token": lease}, headers=worker).status_code == 409
