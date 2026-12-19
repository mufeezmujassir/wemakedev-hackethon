"""Synthetic execution persistence tests: no agent is run by this suite."""
from datetime import timedelta
from uuid import UUID

from alembic import command
from alembic.config import Config
from conftest import headers
from sqlalchemy import create_engine, inspect, select
from test_api import requirement_data, ticket

from app.models import (
    AgentExecutionStep,
    AgentJob,
    AgentRun,
    AuditEvent,
    InvestigationEvidence,
    Ticket,
    TicketMessage,
)
from app.services.workflows import now

WORKER = {"X-Internal-Token": "test-only-worker-secret-32-characters-minimum"}


def claimed(client, db, customer, worker="w1"):
    ticket_id = ticket(client, customer).json()["data"]["id"]
    job = db.scalar(select(AgentJob).where(AgentJob.ticket_id == UUID(ticket_id)))
    response = client.post(f"/api/v1/internal/jobs/{job.id}/claim", json={"worker_id": worker}, headers=WORKER)
    assert response.status_code == 200, response.text
    lease = response.json()["data"]["lease_token"]
    body = {"worker_id": worker, "lease_token": lease}
    read_headers = WORKER | {"X-Worker-ID": worker, "X-Lease-Token": lease}
    return job, ticket_id, body, read_headers


def test_context_scopes_tenants_and_requires_lease(client, db, identities):
    a, b, customer, other, qa, admin = identities
    job, ticket_id, body, read_headers = claimed(client, db, customer)
    ticket(client, other)
    foreign = client.post("/api/v1/requirements", json=requirement_data(b) | {"requirement_key": "B"}, headers=headers(qa)).json()["data"]
    active = client.post("/api/v1/requirements", json=requirement_data(a), headers=headers(qa)).json()["data"]
    assert client.post(f"/api/v1/requirements/{active['id']}/approve", json={"notes": "yes"}, headers=headers(admin)).status_code == 200
    assert client.post(f"/api/v1/requirements/{foreign['id']}/approve", json={"notes": "yes"}, headers=headers(admin)).status_code == 200
    case = client.post(f"/api/v1/requirements/{active['id']}/test-cases", json={"test_case_key": "T-SCOPE", "title": "Synthetic test", "test_type": "API", "test_steps": ["call"], "expected_result": {"status": 200}}, headers=headers(qa)).json()["data"]
    assert client.post(f"/api/v1/test-cases/{case['id']}/approve", json={"notes": "yes"}, headers=headers(admin)).status_code == 200
    client.post(f"/api/v1/tickets/{ticket_id}/messages", json={"message": "public"}, headers=headers(customer))
    client.post(f"/api/v1/tickets/{ticket_id}/messages", json={"message": "private", "visibility": "INTERNAL"}, headers=headers(qa))
    url = f"/api/v1/internal/jobs/{job.id}/context"
    assert client.get(url, headers=WORKER).status_code == 422
    assert client.get(url, headers=WORKER | {"X-Worker-ID": "wrong", "X-Lease-Token": body["lease_token"]}).status_code == 409
    context = client.get(url, headers=read_headers)
    assert context.status_code == 200, context.text
    payload = context.json()["data"]
    assert payload["ticket"]["id"] == ticket_id
    assert [r["id"] for r in payload["requirements"]] == [active["id"]]
    assert [t["id"] for t in payload["test_cases"]] == [case["id"]]
    assert [m["message"] for m in payload["messages"]] == ["public"]
    assert str(b.id) not in context.text and "private" not in context.text


def test_run_step_evidence_idempotency_and_staff_boundary(client, db, identities):
    _, _, customer, _, qa, _ = identities
    job, ticket_id, body, read_headers = claimed(client, db, customer)
    prefix = f"/api/v1/internal/jobs/{job.id}/runs"
    payload = body | {"source_revision": "abc123", "provider_name": "synthetic", "model_name": "mock"}
    created = client.post(prefix, json=payload, headers=WORKER)
    assert created.status_code == 201, created.text
    run = created.json()["data"]
    run_id = run["id"]
    assert run["run_number"] == 1 and run["input_snapshot"]["ticket"]["id"] == ticket_id
    assert run["current_stage"] == "CONTEXT_LOADING" and run["total_steps"] == 0
    assert "lease_token" not in created.text
    assert client.post(prefix, json=payload, headers=WORKER).json()["data"]["id"] == run_id
    assert client.get(prefix + "/latest", headers=read_headers).json()["data"]["id"] == run_id
    assert client.get(prefix + "/latest", headers=WORKER).status_code == 422
    step_url = f"/api/v1/internal/runs/{run_id}/steps"
    step_data = body | {"step_key": "triage", "sequence_number": 1, "agent_name": "mock", "step_type": "CLASSIFICATION", "input_summary": "synthetic"}
    step = client.post(step_url, json=step_data, headers=WORKER)
    assert step.status_code == 201, step.text
    step_id = step.json()["data"]["id"]
    assert step.json()["data"]["input_summary"] == {"text": "synthetic"}
    assert step.json()["data"]["sequence_number"] == 1
    assert client.post(step_url, json=step_data, headers=WORKER).json()["data"]["id"] == step_id
    assert client.post(step_url, json=step_data | {"input_summary": "different"}, headers=WORKER).status_code == 409
    step_finished = client.patch(f"/api/v1/internal/steps/{step_id}", json=body | {"status": "COMPLETED", "output_summary": "done", "validation_errors": [], "duration_ms": 11}, headers=WORKER)
    assert step_finished.status_code == 200, step_finished.text
    assert step_finished.json()["data"]["output_summary"] == {"text": "done"}
    assert step_finished.json()["data"]["finished_at"] is not None
    ev_url = f"/api/v1/internal/runs/{run_id}/evidence"
    evidence_data = body | {"evidence_key": "synthetic-evidence", "evidence_type": "TEST_RESULT", "summary": "synthetic observation", "step_id": step_id, "stdout": "test passed", "actual_result": {"passed": True}}
    assert client.post(ev_url, json=evidence_data | {"evidence_key": "wrong-step", "step_id": str(UUID(int=1))}, headers=WORKER).status_code == 409
    assert client.post(ev_url, json=evidence_data | {"evidence_key": "wrong-requirement", "requirement_id": str(UUID(int=1))}, headers=WORKER).status_code == 409
    evidence = client.post(ev_url, json=evidence_data, headers=WORKER)
    assert evidence.status_code == 201, evidence.text
    assert client.post(ev_url, json=evidence_data, headers=WORKER).json()["data"]["id"] == evidence.json()["data"]["id"]
    assert client.post(ev_url, json=evidence_data | {"stdout": "changed"}, headers=WORKER).status_code == 409
    assert client.post(ev_url, json=evidence_data | {"evidence_key": "bad", "stdout": "api_key=secret"}, headers=WORKER).status_code == 422
    execution = body | {"evidence_key": "tool-test-1", "evidence_type": "TEST_EXECUTION", "summary": "Synthetic tool report", "tool_name": "run_approved_test", "source_revision": "abc123", "actual_result": {"exit_code": 0, "duration_ms": 123, "timed_out": False, "infrastructure_failure": False}, "content": {"tests": 1}}
    assert client.post(ev_url, json=execution | {"evidence_key": "malformed", "exit_code": 1}, headers=WORKER).status_code == 422
    execution_result = client.post(ev_url, json=execution, headers=WORKER)
    assert execution_result.status_code == 201, execution_result.text
    assert execution_result.json()["data"]["exit_code"] == 0
    assert execution_result.json()["data"]["duration_ms"] == 123
    assert len(execution_result.json()["data"]["content_sha256"]) == 64
    assert client.post(ev_url, json=execution, headers=WORKER).json()["data"]["id"] == execution_result.json()["data"]["id"]
    worker_report = body | {"evidence_key": "tool-test-2", "evidence_type": "TEST_FAILURE", "title": "Actual tool run", "summary": "Synthetic failure", "tool_name": "run_approved_test", "tool_arguments": {"selector": "tests/test_synthetic.py"}, "source_revision": "abc123", "source_reference": "tests/test_synthetic.py", "exit_code": 1, "duration_ms": 321, "metadata_json": {"timed_out": False, "infrastructure_failure": False}, "stdout": "1 failed"}
    worker_result = client.post(ev_url, json=worker_report, headers=WORKER)
    assert worker_result.status_code == 201, worker_result.text
    assert worker_result.json()["data"]["actual_result"] == {"exit_code": 1, "duration_ms": 321, "timed_out": False, "infrastructure_failure": False}
    assert client.post(ev_url, json=worker_report | {"evidence_key": "bad-digest", "content_sha256": "abcd"}, headers=WORKER).status_code == 422
    source_digest = "a" * 64
    source_report = body | {"evidence_key": "source", "evidence_type": "SOURCE_CODE_REFERENCE", "summary": "Read synthetic source", "content_sha256": source_digest, "source_reference": "synthetic.py"}
    assert client.post(ev_url, json=source_report, headers=WORKER).json()["data"]["content_sha256"] == source_digest
    assert client.get(ev_url, headers=WORKER).status_code == 422
    assert client.get(ev_url, headers=read_headers).json()["pagination"]["total"] == 4
    patch_url = f"/api/v1/internal/runs/{run_id}"
    final = body | {"status": "COMPLETED", "current_stage": "FINISHED", "result_summary": "synthetic complete"}
    assert client.patch(patch_url, json=final, headers=WORKER).status_code == 200
    assert client.patch(patch_url, json=final, headers=WORKER).status_code == 200
    assert client.patch(patch_url, json=body | {"status": "FAILED", "current_stage": "FINISHED"}, headers=WORKER).status_code == 409
    assert client.post(ev_url, json=evidence_data | {"evidence_key": "late"}, headers=WORKER).status_code == 409
    assert client.get("/api/v1/agent-runs", headers=headers(customer)).status_code == 403
    assert client.get(f"/api/v1/tickets/{ticket_id}/agent-runs", headers=headers(customer)).status_code == 403
    assert client.get("/api/v1/agent-runs", headers=headers(qa)).json()["pagination"]["total"] == 1
    assert client.get(f"/api/v1/agent-runs/{run_id}/steps", headers=headers(qa)).json()["pagination"]["total"] == 1
    assert client.get(f"/api/v1/agent-runs/{run_id}/evidence", headers=headers(qa)).json()["pagination"]["total"] == 4
    assert client.get(f"/api/v1/tickets/{ticket_id}/agent-runs", headers=headers(qa)).json()["pagination"]["total"] == 1
    assert db.scalar(select(AgentRun)).id == UUID(run_id)
    assert db.scalar(select(AgentRun)).total_steps == 1
    assert db.scalar(select(AgentExecutionStep)).id == UUID(step_id)
    assert db.scalar(select(InvestigationEvidence)).id == UUID(evidence.json()["data"]["id"])


def test_clarification_finalization_is_atomic_and_idempotent(client, db, identities):
    _, _, customer, _, qa, _ = identities
    job, ticket_id, body, _ = claimed(client, db, customer)
    run = client.post(f"/api/v1/internal/jobs/{job.id}/runs", json=body, headers=WORKER).json()["data"]
    path = f"/api/v1/internal/runs/{run['id']}"
    missing = body | {"status": "COMPLETED", "current_stage": "FINISHED", "outcome": "AWAITING_CLARIFICATION"}
    assert client.patch(path, json=missing, headers=WORKER).status_code == 400
    assert db.get(Ticket, UUID(ticket_id)).status == "RECEIVED"
    request = body | {"status": "COMPLETED", "current_stage": "FINISHED", "result_summary": {"outcome": "AWAITING_CLARIFICATION", "triage": {"clarification_questions": ["Which synthetic configuration was used?"]}}}
    for _ in range(2):
        response = client.patch(path, json=request, headers=WORKER)
        assert response.status_code == 200, response.text
    db.expire_all()
    assert db.get(Ticket, UUID(ticket_id)).status == "AWAITING_INFORMATION"
    messages = db.scalars(select(TicketMessage).where(TicketMessage.ticket_id == UUID(ticket_id))).all()
    assert len(messages) == 1 and messages[0].message_type == "CLARIFICATION_REQUEST"
    assert messages[0].visibility == "PUBLIC"
    assert db.scalar(select(AuditEvent).where(AuditEvent.source_event_id == f"run:{run['id']}:clarification"))
    assert client.get(f"/api/v1/tickets/{ticket_id}/messages", headers=headers(customer)).json()["pagination"]["total"] == 1
    assert client.get(f"/api/v1/agent-runs/{run['id']}", headers=headers(qa)).status_code == 200


def test_completed_run_reclaim_reconciles_same_identity(client, db, identities):
    _, _, customer, _, _, _ = identities
    job, _, old, _ = claimed(client, db, customer)
    endpoint = f"/api/v1/internal/jobs/{job.id}/runs"
    run = client.post(endpoint, json=old, headers=WORKER).json()["data"]
    final = old | {"status": "COMPLETED", "current_stage": "FINISHED", "result_summary": {"outcome": "ESCALATED", "reason": "synthetic"}}
    assert client.patch(f"/api/v1/internal/runs/{run['id']}", json=final, headers=WORKER).status_code == 200
    job.lease_expires_at = now() - timedelta(seconds=1)
    db.commit()
    claim = client.post(f"/api/v1/internal/jobs/{job.id}/claim", json={"worker_id": "w2"}, headers=WORKER)
    assert claim.status_code == 200, claim.text
    new = {"worker_id": "w2", "lease_token": claim.json()["data"]["lease_token"]}
    recovered = client.post(endpoint, json=new, headers=WORKER)
    assert recovered.status_code == 201, recovered.text
    assert recovered.json()["data"]["id"] == run["id"]
    assert recovered.json()["data"]["status"] == "COMPLETED"
    assert recovered.json()["data"]["recovery_count"] == 1
    assert recovered.json()["data"]["finished_at"] is not None
    assert client.post(endpoint, json=new, headers=WORKER).json()["data"]["id"] == run["id"]


def test_reclaim_recovers_previous_run_and_fences_writes(client, db, identities):
    _, _, customer, _, _, _ = identities
    job, _, old, _ = claimed(client, db, customer)
    prefix = f"/api/v1/internal/jobs/{job.id}/runs"
    previous = client.post(prefix, json=old, headers=WORKER).json()["data"]
    job.lease_expires_at = now() - timedelta(seconds=1)
    db.commit()
    claim = client.post(f"/api/v1/internal/jobs/{job.id}/claim", json={"worker_id": "w2"}, headers=WORKER)
    assert claim.status_code == 200
    new = {"worker_id": "w2", "lease_token": claim.json()["data"]["lease_token"]}
    assert client.patch(f"/api/v1/internal/runs/{previous['id']}", json=old | {"status": "COMPLETED", "current_stage": "FINISHED"}, headers=WORKER).status_code == 409
    assert client.get(prefix + "/latest", headers=WORKER | {"X-Worker-ID": "w1", "X-Lease-Token": old["lease_token"]}).status_code == 409
    current = client.post(prefix, json=new, headers=WORKER)
    assert current.status_code == 201, current.text
    assert current.json()["data"]["id"] == previous["id"]
    assert current.json()["data"]["run_number"] == 1
    db.refresh(db.get(AgentRun, UUID(previous["id"])))
    assert db.get(AgentRun, UUID(previous["id"])).status == "PENDING"
    assert db.get(AgentRun, UUID(previous["id"])).recovery_count == 1
    assert client.post(prefix, json=new, headers=WORKER).json()["data"]["id"] == current.json()["data"]["id"]


def test_reclaimed_running_step_reuses_identity_without_duplicate(client, db, identities):
    _, _, customer, _, _, _ = identities
    job, _, first, _ = claimed(client, db, customer)
    prefix = f"/api/v1/internal/jobs/{job.id}/runs"
    run_id = client.post(prefix, json=first, headers=WORKER).json()["data"]["id"]
    path = f"/api/v1/internal/runs/{run_id}/steps"
    original = first | {"step_key": "investigate-v1", "sequence_number": 3,
                        "agent_name": "INVESTIGATION_AGENT", "step_type": "AGENT_EXECUTION",
                        "status": "RUNNING", "input_summary": {"stage": "investigate-v1"}}
    step = client.post(path, json=original, headers=WORKER).json()["data"]
    job.lease_expires_at = now() - timedelta(seconds=1)
    db.commit()
    claim = client.post(f"/api/v1/internal/jobs/{job.id}/claim", json={"worker_id": "w2"}, headers=WORKER)
    assert claim.status_code == 200
    recovered = {"worker_id": "w2", "lease_token": claim.json()["data"]["lease_token"]}
    assert client.post(prefix, json=recovered, headers=WORKER).json()["data"]["id"] == run_id
    replay = client.post(path, json=original | recovered | {"sequence_number": 1}, headers=WORKER)
    assert replay.status_code == 201, replay.text
    assert replay.json()["data"]["id"] == step["id"]
    assert db.scalar(select(AgentRun).where(AgentRun.id == UUID(run_id))).total_steps == 1
    assert len(db.scalars(select(AgentExecutionStep).where(AgentExecutionStep.run_id == UUID(run_id))).all()) == 1


def test_frozen_migration_and_downgrade(tmp_path, monkeypatch):
    from app.core.config import get_settings

    path = tmp_path / "migrated.db"
    url = f"sqlite:///{path.as_posix()}"
    cfg = Config("alembic.ini")
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    try:
        command.upgrade(cfg, "head")
        engine = create_engine(url)
        assert {"agent_runs", "agent_execution_steps", "investigation_evidence", "promise_gate_evaluations", "promise_gate_requirement_checks", "repair_runs", "repair_attempts"}.issubset(inspect(engine).get_table_names())
        assert {"total_steps", "finished_at", "current_stage", "input_snapshot", "source_tree_hash"}.issubset({c["name"] for c in inspect(engine).get_columns("agent_runs")})
        assert {"attempt_number", "sequence_number", "input_summary", "output_summary", "validation_errors", "duration_ms", "finished_at"}.issubset({c["name"] for c in inspect(engine).get_columns("agent_execution_steps")})
        assert {"content", "exit_code", "duration_ms", "content_sha256", "metadata_json", "collected_at"}.issubset({c["name"] for c in inspect(engine).get_columns("investigation_evidence")})
        command.downgrade(cfg, "20260401_01")
        assert "agent_runs" not in inspect(engine).get_table_names()
        engine.dispose()
    finally:
        get_settings.cache_clear()
