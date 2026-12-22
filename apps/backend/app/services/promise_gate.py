"""Fail-closed, project-independent Customer Promise Gate policy."""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models import (
    AgentJob,
    AgentRun,
    InvestigationEvidence,
    ProjectExecutionProfile,
    ProjectRepository,
    PromiseGateEvaluation,
    PromiseGateRequirementCheck,
)
from app.repositories.agent_runs import context as job_context
from app.services.commercial import project_context

POLICY_VERSION = "04.1"
TRANSIENT_EVIDENCE = {"provider", "timeout", "infrastructure"}


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def snapshot_hash(snapshot: dict) -> str:
    return hashlib.sha256(_canonical(snapshot).encode()).hexdigest()


def _snapshot(run: AgentRun, job: AgentJob, profile: ProjectExecutionProfile, repository: ProjectRepository) -> dict:
    context = run.input_snapshot or {}
    return {
        "organization_id": str(job.organization_id),
        "project_id": str(job.project_id),
        "repository_id": str(job.repository_id),
        "execution_profile_id": str(job.execution_profile_id),
        "source_revision": run.source_revision,
        "source_tree_hash": run.source_tree_hash,
        "repository": {"id": str(repository.id), "status": repository.status, "workspace_reference": repository.workspace_reference},
        "execution_profile": {"id": str(profile.id), "version": profile.profile_version, "runner_type": profile.runner_type,
                              "approved_test_roots": profile.approved_test_roots, "allowed_source_roots": profile.allowed_source_roots,
                              "protected_paths": profile.protected_paths},
        "requirements": context.get("requirements", []),
        "test_cases": context.get("test_cases", []),
    }


def _requirements_current(db, run, job):
    fresh = job_context(db, job)
    original = run.input_snapshot or {}
    for name in ("requirements", "test_cases"):
        versions = {row["id"]: row["version"] for row in fresh[name]}
        if versions != {row["id"]: row["version"] for row in original.get(name, [])}:
            return False
    return True


def _evidence_is_genuine(item: InvestigationEvidence, source_revision: str | None) -> bool:
    result = item.actual_result or {}
    return (item.evidence_type == "TEST_FAILURE" and item.tool_name == "run_approved_test"
            and item.source_revision == source_revision and item.exit_code == 1
            and result.get("infrastructure_failure") is False and result.get("timed_out") is False
            and not any(str(item.evidence_type).lower() in TRANSIENT_EVIDENCE for _ in [0]))


def _result(run: AgentRun, decision: str, reasons: list[str], summary: str, **extra) -> dict:
    return {"evaluation_type": "PRE_REPAIR" if extra.pop("pre", False) else "POST_REPAIR", "decision": decision,
            "repair_authorized": decision == "PASSED", "organization_id": str(run.organization_id),
            "project_id": str(run.project_id), "investigation_run_id": str(run.id),
            "blocking_reasons": reasons, "decision_summary": summary, **extra}


def _save_evaluation(db: Session, *, run: AgentRun, job: AgentJob, snapshot: dict, kind: str, key: str,
                     decision: str, reasons: list[str], result: dict, checks: list[dict] | None = None,
                     candidate: dict | None = None) -> PromiseGateEvaluation:
    existing = db.scalar(select(PromiseGateEvaluation).where(PromiseGateEvaluation.idempotency_key == key))
    if existing:
        return existing
    evaluation = PromiseGateEvaluation(
        organization_id=run.organization_id, project_id=run.project_id, repository_id=run.repository_id,
        execution_profile_id=run.execution_profile_id, ticket_id=job.ticket_id, job_id=job.id,
        investigation_run_id=run.id, evaluation_type=kind, candidate_reference=(candidate or {}).get("candidate_reference"),
        baseline_revision=run.source_revision, baseline_source_tree_hash=run.source_tree_hash,
        candidate_revision=(candidate or {}).get("candidate_revision"), candidate_source_tree_hash=(candidate or {}).get("candidate_source_tree_hash"),
        requirement_snapshot_hash=snapshot_hash(snapshot), requirement_snapshot=snapshot, policy_version=POLICY_VERSION,
        status="COMPLETED", decision=decision, decision_summary=result["decision_summary"], blocking_reasons=reasons,
        result=result, idempotency_key=key, started_at=datetime.now(UTC), completed_at=datetime.now(UTC),
    )
    if kind == "PRE_REPAIR" and job.ticket.status == "INVESTIGATING":
        if decision == "PASSED":
            job.ticket.status = "REPRODUCED"
            job.ticket.classification = "CONFIRMED_BUG"
        else:
            job.ticket.status = "ESCALATED"
    db.add(evaluation)
    db.flush()
    for check in checks or []:
        db.add(PromiseGateRequirementCheck(evaluation_id=evaluation.id, **check))
    db.commit()
    db.refresh(evaluation)
    return evaluation


def authorize_repair(db: Session, run_id: UUID, repair_scope: dict) -> PromiseGateEvaluation:
    run = db.get(AgentRun, run_id)
    if run is None:
        raise DomainError("NOT_FOUND", "Investigation run not found", 404)
    job = db.get(AgentJob, run.job_id)
    if job is None or not all((job.organization_id, job.project_id, job.repository_id, job.execution_profile_id)):
        raise DomainError("UNAUTHORIZED_PROJECT", "Complete trusted project context is required", 409)
    project, repository, profile = project_context(db, job.project_id)
    if project.organization_id != job.organization_id or run.project_id != job.project_id or run.organization_id != job.organization_id:
        raise DomainError("UNAUTHORIZED_PROJECT", "Investigation ownership mismatch", 409)
    if repository.id != job.repository_id or profile.id != job.execution_profile_id:
        raise DomainError("REPOSITORY_ACCESS_BLOCKED", "Job repository/profile is not the active project context", 409)
    if not _requirements_current(db, run, job):
        raise DomainError("STALE_EVALUATION", "Requirements changed since investigation", 409)
    snapshot = _snapshot(run, job, profile, repository)
    key = f"pre:{run.id}:{snapshot_hash(snapshot)}:{hashlib.sha256(_canonical(repair_scope).encode()).hexdigest()}"
    reasons: list[str] = []
    context = run.input_snapshot or {}
    if run.status != "COMPLETED" or run.current_stage != "FINISHED": reasons.append("INVESTIGATION_INCOMPLETE")
    triage = (run.result or {}).get("triage", {})
    verification = (run.result or {}).get("verification", {})
    investigation = (run.result or {}).get("investigation", {})
    if triage.get("classification") not in {"SUSPECTED_BUG", "CONFIRMED_BUG"}: reasons.append("FEATURE_NOT_AUTHORIZED" if triage.get("classification") == "FEATURE_REQUEST" else "REQUIREMENT_NOT_DEFINED")
    if project.execution_policy != "BUG_FIX_ONLY" or context.get("project", {}).get("execution_policy") != "BUG_FIX_ONLY" or repair_scope.get("policy") != "BUG_FIX_ONLY": reasons.append("REPAIR_SCOPE_INVALID")
    applicable = {str(item["id"]): item for item in context.get("requirements", [])}
    requested = set(map(str, repair_scope.get("requirement_ids", [])))
    if not run.source_revision or not run.source_tree_hash: reasons.append("BASELINE_MISSING")
    if not requested or not requested.issubset(applicable): reasons.append("REQUIREMENT_NOT_DEFINED")
    evidence_ids = set(map(str, investigation.get("evidence_ids", [])))
    evidence = db.scalars(select(InvestigationEvidence).where(InvestigationEvidence.run_id == run.id)).all()
    if not evidence_ids or not evidence_ids.issubset({str(item.id) for item in evidence}) or not any(str(item.id) in evidence_ids and _evidence_is_genuine(item, run.source_revision) for item in evidence): reasons.append("INSUFFICIENT_REPRODUCTION_EVIDENCE")
    if verification.get("verification_status") != "VERIFIED" or verification.get("reproduction_confirmed") is not True: reasons.append("VERIFICATION_INCOMPLETE")
    paths = repair_scope.get("source_paths", [])
    if not paths or any(not isinstance(path, str) or path.startswith(("/", "\\")) or ".." in path.split("/") for path in paths): reasons.append("REPAIR_SCOPE_INVALID")
    for path in paths:
        if (not isinstance(path, str) or ":" in path or chr(92) in path or
                any(part in {"", ".", ".."} for part in path.split("/")) or
                not any(path.startswith(root.rstrip("/") + "/") for root in profile.allowed_source_roots) or
                any(path == root or path.startswith(root + "/") for root in profile.protected_paths + profile.approved_test_roots)):
            reasons.append("REPAIR_SCOPE_INVALID")
    decision = "PASSED" if not reasons else "BLOCKED"
    result = _result(run, decision, sorted(set(reasons)), "Repair scope authorized" if not reasons else "Repair authorization blocked", pre=True,
                     authorized_scope=repair_scope, approved_requirement_version_ids=sorted(requested.intersection(applicable)), authorized_source_paths=paths,
                     protected_paths=profile.protected_paths)
    return _save_evaluation(db, run=run, job=job, snapshot=snapshot, kind="PRE_REPAIR", key=key, decision=decision, reasons=sorted(set(reasons)), result=result, candidate=None)


def evaluate_candidate(db: Session, evaluation_id: UUID, candidate: dict) -> PromiseGateEvaluation:
    pre = db.get(PromiseGateEvaluation, evaluation_id)
    if pre is None or pre.evaluation_type != "PRE_REPAIR" or pre.decision != "PASSED":
        raise DomainError("INVALID_STATE", "A passed pre-repair authorization is required", 409)
    run = db.get(AgentRun, pre.investigation_run_id)
    job = db.get(AgentJob, pre.job_id)
    if run is None or job is None:
        raise DomainError("NOT_FOUND", "Evaluation execution context not found", 404)
    project, repository, profile = project_context(db, job.project_id)
    if project.organization_id != job.organization_id:
        raise DomainError("UNAUTHORIZED_PROJECT", "Project ownership changed", 409)
    current = _snapshot(run, job, profile, repository)
    if not _requirements_current(db, run, job) or snapshot_hash(current) != pre.requirement_snapshot_hash:
        pre.status = "STALE"; pre.decision = "BLOCKED"; pre.blocking_reasons = ["REQUIREMENT_SNAPSHOT_STALE"]; db.commit()
        raise DomainError("STALE_EVALUATION", "Requirement or execution context changed; reevaluation required", 409)
    reasons: list[str] = []
    modified = set(candidate.get("modified_paths", []))
    protected = set(profile.protected_paths) | {".github", "sonar-project.properties"}
    if any(path in protected or any(path.startswith(f"{item}/") for item in protected) for path in modified): reasons.append("PROTECTED_ARTIFACT_MODIFIED")
    authorized = set(pre.result.get("authorized_source_paths", []))
    if not modified or not modified.issubset(authorized): reasons.append("REPAIR_SCOPE_INVALID")
    if candidate.get("candidate_revision") == pre.baseline_revision: reasons.append("SOURCE_REVISION_CHANGED")
    target = candidate.get("target_test", {})
    protected_results = candidate.get("protected_tests", {})
    if target.get("exit_code") != 0 or target.get("infrastructure_failure") or target.get("timed_out"): reasons.append("TARGET_DEFECT_NOT_RESOLVED")
    if not protected_results or any(value.get("exit_code") != 0 or value.get("timed_out") or value.get("infrastructure_failure") for value in protected_results.values()): reasons.append("PROTECTED_REGRESSION")
    sonar = candidate.get("sonarqube_status", "NOT_EXECUTED")
    if sonar != "PASSED" or candidate.get("sonarqube_source_identity") != candidate.get("candidate_source_tree_hash"): reasons.append("SONARQUBE_NOT_PASSED")
    decision = "PASSED" if not reasons else "REJECTED"
    result = {"evaluation_type": "POST_REPAIR", "decision": decision, "target_defect_resolved": not any(x == "TARGET_DEFECT_NOT_RESOLVED" for x in reasons),
              "protected_regressions_passed": not any(x == "PROTECTED_REGRESSION" for x in reasons), "protected_artifacts_unchanged": "PROTECTED_ARTIFACT_MODIFIED" not in reasons,
              "requirements_preserved": not any(x in reasons for x in ("PROTECTED_REGRESSION", "REPAIR_SCOPE_INVALID")), "sonarqube_status": sonar,
              "pull_request_eligible": decision == "PASSED", "blocking_reasons": sorted(set(reasons)), "decision_summary": "Candidate satisfies all checks" if not reasons else "Candidate evaluation blocked", "evidence_ids": []}
    def test_summary(record):
        return {key: record.get(key) for key in ("selector", "exit_code", "duration_ms", "timed_out", "infrastructure_failure")}

    result["test_evidence"] = {"target": test_summary(target), "protected": {
        name: test_summary(record) for name, record in protected_results.items()
    }}
    key = f"post:{pre.id}:{candidate['candidate_revision']}:{candidate['candidate_source_tree_hash']}"
    return _save_evaluation(db, run=run, job=job, snapshot=current, kind="POST_REPAIR", key=key, decision=decision, reasons=sorted(set(reasons)), result=result, candidate=candidate)
