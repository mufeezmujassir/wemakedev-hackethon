from datetime import UTC, datetime
from uuid import uuid4

from app.models import (
    AgentJob,
    AgentRun,
    InvestigationEvidence,
    Organization,
    Project,
    ProjectExecutionProfile,
    ProjectRepository,
    Requirement,
    Tenant,
    Ticket,
    User,
)
from app.services.promise_gate import (
    authorize_repair,
    evaluate_candidate,
    snapshot_hash,
)


def gate_fixture(db, *, classification="SUSPECTED_BUG", verified=True):
    tenant = Tenant(name="Gate customer", slug=f"gate-{uuid4().hex[:8]}")
    user = User(full_name="Gate admin", email=f"{uuid4().hex}@example.com", password_hash="hash", role="ADMIN")
    organization = Organization(name="Gate vendor", slug=f"vendor-{uuid4().hex[:8]}")
    project = Project(organization=organization, project_code="GENERIC", name="Generic project", execution_policy="BUG_FIX_ONLY")
    repository = ProjectRepository(project=project, repository_name="generic", provider="LOCAL_WORKSPACE", workspace_reference="examples/MiniERP", technology_stack=["synthetic"])
    db.add_all([user, tenant, organization, project, repository])
    db.flush()
    profile = ProjectExecutionProfile(project_id=project.id, repository_id=repository.id, profile_version=1, runner_type="PYTEST", executable_reference="python", working_directory="examples/MiniERP", approved_command_templates=["pytest {selector}"], approved_test_roots=["tests"], allowed_source_roots=["app"], protected_paths=["tests", ".env"], approved_by=user.id, status="ACTIVE")
    requirement = Requirement(requirement_key=f"GATE-{uuid4().hex[:8]}", organization_id=organization.id, project_id=project.id, scope="PROJECT", title="Existing behavior", description="Existing behavior", module="orders", business_rule="must work", expected_behavior="works", acceptance_criteria=["works"], priority="HIGH", status="ACTIVE", source_type="ADMIN_DEFINED", version=1, created_by=user.id, approved_by=user.id, approved_at=datetime.now(UTC))
    ticket = Ticket(ticket_number=f"PG-{uuid4().hex[:10]}", tenant_id=tenant.id, organization_id=organization.id, project_id=project.id, created_by=user.id, title="Bug", description="Bug")
    db.add_all([profile, requirement, ticket])
    db.flush()
    job = AgentJob(ticket=ticket, organization_id=organization.id, project_id=project.id, repository_id=repository.id, execution_profile_id=profile.id, idempotency_key=f"gate:{uuid4()}", max_attempts=3)
    db.add(job)
    db.flush()
    revision = "a" * 40
    run = AgentRun(job=job, run_number=1, worker_id="worker", lease_token=uuid4(), status="COMPLETED", current_stage="FINISHED", source_revision=revision, source_tree_hash="b" * 64, organization_id=organization.id, project_id=project.id, repository_id=repository.id, execution_profile_id=profile.id, input_snapshot={"project": {"execution_policy": "BUG_FIX_ONLY"}, "requirements": [{"id": str(requirement.id), "version": 1}], "test_cases": []}, result={"triage": {"classification": classification}, "investigation": {"evidence_ids": []}, "verification": {"verification_status": "VERIFIED" if verified else "INCONCLUSIVE", "reproduction_confirmed": verified}})
    db.add(run)
    db.flush()
    evidence = InvestigationEvidence(run=run, evidence_key="repro", evidence_type="TEST_FAILURE", tool_name="run_approved_test", summary="actual failure", source_revision=revision, exit_code=1, actual_result={"exit_code": 1, "duration_ms": 1, "timed_out": False, "infrastructure_failure": False}, content_sha256="c" * 64)
    db.add(evidence)
    db.flush()
    run.result["investigation"]["evidence_ids"] = [str(evidence.id)]
    db.commit()
    return run, requirement


def scope(requirement):
    return {"source_paths": ["app/services/orders.py"], "proposed_strategy": "restore approved behavior", "requirement_ids": [str(requirement.id)], "expected_behavior": "works", "observed_behavior": "fails", "protected_test_ids": [], "policy": "BUG_FIX_ONLY"}


def test_snapshot_hash_is_deterministic_and_authorized_fixture_passes(db):
    run, requirement = gate_fixture(db)
    first = snapshot_hash({"b": 2, "a": 1})
    second = snapshot_hash({"a": 1, "b": 2})
    assert first == second
    gate = authorize_repair(db, run.id, scope(requirement))
    assert gate.decision == "PASSED"
    assert gate.result["repair_authorized"] is True
    duplicate = authorize_repair(db, run.id, scope(requirement))
    assert duplicate.id == gate.id


def test_feature_and_incomplete_investigations_are_blocked(db):
    feature_run, requirement = gate_fixture(db, classification="FEATURE_REQUEST")
    feature = authorize_repair(db, feature_run.id, scope(requirement))
    assert feature.decision == "BLOCKED"
    assert "FEATURE_NOT_AUTHORIZED" in feature.blocking_reasons
    incomplete_run, requirement = gate_fixture(db, verified=False)
    incomplete = authorize_repair(db, incomplete_run.id, scope(requirement))
    assert incomplete.decision == "BLOCKED"
    assert "VERIFICATION_INCOMPLETE" in incomplete.blocking_reasons


def test_missing_sonar_result_blocks_pull_request_eligibility(db):
    run, requirement = gate_fixture(db)
    pre = authorize_repair(db, run.id, scope(requirement))
    candidate = evaluate_candidate(db, pre.id, {"candidate_reference": "synthetic-candidate", "candidate_revision": "candidate", "candidate_source_tree_hash": "d" * 64, "modified_paths": ["app/services/orders.py"], "protected_path_hashes": {}, "target_test": {"exit_code": 0, "timed_out": False, "infrastructure_failure": False}, "protected_tests": {"protected": {"exit_code": 0}}, "sonarqube_status": "NOT_EXECUTED"})
    assert candidate.decision == "REJECTED"
    assert "SONARQUBE_NOT_PASSED" in candidate.blocking_reasons
    assert candidate.result["pull_request_eligible"] is False


def test_failed_target_and_protected_regressions_are_rejected(db):
    run, requirement = gate_fixture(db)
    pre = authorize_repair(db, run.id, scope(requirement))
    candidate = evaluate_candidate(db, pre.id, {"candidate_reference": "synthetic-candidate", "candidate_revision": "candidate-2", "candidate_source_tree_hash": "e" * 64, "modified_paths": ["app/services/orders.py"], "protected_path_hashes": {}, "target_test": {"exit_code": 1, "timed_out": False, "infrastructure_failure": False}, "protected_tests": {"protected": {"exit_code": 1}}, "sonarqube_status": "PASSED", "sonarqube_source_identity": "e" * 64})
    assert candidate.decision == "REJECTED"
    assert "TARGET_DEFECT_NOT_RESOLVED" in candidate.blocking_reasons
    assert "PROTECTED_REGRESSION" in candidate.blocking_reasons


def test_protected_artifact_tampering_is_rejected(db):
    run, requirement = gate_fixture(db)
    pre = authorize_repair(db, run.id, scope(requirement))
    candidate = evaluate_candidate(db, pre.id, {"candidate_reference": "synthetic-candidate", "candidate_revision": "candidate-3", "candidate_source_tree_hash": "f" * 64, "modified_paths": ["tests/test_orders.py"], "protected_path_hashes": {}, "target_test": {"exit_code": 0, "timed_out": False, "infrastructure_failure": False}, "protected_tests": {"protected": {"exit_code": 0}}, "sonarqube_status": "PASSED", "sonarqube_source_identity": "f" * 64})
    assert candidate.decision == "REJECTED"
    assert "PROTECTED_ARTIFACT_MODIFIED" in candidate.blocking_reasons


def test_scope_is_bound_to_project_and_authorization(db):
    import pytest

    from app.core.exceptions import DomainError
    from app.services.repairs import create_repair

    run, requirement = gate_fixture(db)
    original = scope(requirement)
    for path in ["tests/test_orders.py", "app/../tests/x.py", "D:/other/x.py", "app\\..\\x.py"]:
        gate = authorize_repair(db, run.id, dict(original, source_paths=[path]))
        assert gate.decision == "BLOCKED"
    mixed = dict(original, requirement_ids=[str(requirement.id), str(uuid4())])
    assert "REQUIREMENT_NOT_DEFINED" in authorize_repair(db, run.id, mixed).blocking_reasons
    gate = authorize_repair(db, run.id, original)
    assert gate.decision == "PASSED"
    with pytest.raises(DomainError):
        create_repair(db, run.id, gate.id, dict(original, source_paths=["app/other.py"]))
    first = create_repair(db, run.id, gate.id, original)
    assert create_repair(db, run.id, gate.id, original).id == first.id
