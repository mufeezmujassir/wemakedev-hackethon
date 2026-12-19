import { spawn } from "node:child_process";
import { access, mkdir } from "node:fs/promises";
import { dirname } from "node:path";
import { SqliteOmegaDurableTaskJournalStore, entrypoint, task } from "@future-agi/omega-core";
import type { BackendClient, Claim, Run } from "./backend.js";
import type { WorkerConfig } from "./config.js";
import { createInvestigationAgents } from "./agents.js";
import { routeTriage, validateEvidence } from "./schemas.js";
import { sourceTreeHash } from "./tree-hash.js";
import { resolveProjectRuntime } from "./runtime.js";
import { runApprovedTest } from "./safety.js";
import { dispatchRepair } from "./repair/dispatcher.js";
import { runSonarQualityGate } from "./repair/sonar.js";

export async function revision(config: WorkerConfig): Promise<string | undefined> {
  try {
    await access(config.targetRepoPath);
    const child = spawn("git", ["-C", config.targetRepoPath, "rev-parse", "HEAD"], {
      shell: false, windowsHide: true, env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot },
    });
    let output = "";
    child.stdout.on("data", (chunk: Buffer) => { output += chunk.toString().slice(0, 100); });
    const exit = await new Promise<number | null>((done, reject) => {
      child.on("error", reject);
      child.on("close", done);
    });
    return exit === 0 && /^[a-f0-9]{40,64}\s*$/.test(output) ? output.trim() : undefined;
  } catch {
    return undefined;
  }
}

export async function openJournal(config: WorkerConfig) {
  await mkdir(dirname(config.sqlitePath), { recursive: true });
  return SqliteOmegaDurableTaskJournalStore.open(config.sqlitePath, { timeoutMs: 5000 });
}

export async function executeInvestigation(config: WorkerConfig, backend: BackendClient, claim: Claim,
  journal: SqliteOmegaDurableTaskJournalStore, signal: AbortSignal) {
  const initialContext = await backend.context(claim);
  const runtimeConfig = await resolveProjectRuntime(config, initialContext);
  const sourceRevision = await revision(runtimeConfig);
  const treeHash = await sourceTreeHash(runtimeConfig);
  const run = await backend.createRun(claim, sourceRevision, treeHash, runtimeConfig.model.split(":")[0], runtimeConfig.model);
  if (run.status === "COMPLETED") {
    const resumable = await backend.resumableRepairs(claim);
    for (const repair of resumable) {
      await dispatchRepair({
        config: runtimeConfig, backend, claim, run, repair,
        scope: { ...(repair.repair_scope as Record<string, unknown>), pre_repair_gate_id: repair.pre_repair_gate_id, target_test_selector: runtimeConfig.allowedTests[0], protected_test_selectors: runtimeConfig.allowedTests.slice(1) },
        testExecutor: (workspace, selector, testSignal) => runApprovedTest({ ...runtimeConfig, targetRepoPath: workspace.path, workingDirectory: workspace.path }, selector, testSignal),
        sonar: (workspace, candidateHash, sonarSignal) => runSonarQualityGate(runtimeConfig.sonarqubeScanner, workspace, candidateHash, sonarSignal),
        signal,
      });
    }
    await backend.complete(claim, { agent_run_id: run.id, outcome: resumable.length ? "REPAIRS_RESUMED" : "ALREADY_FINALIZED" });
    return run;
  }
  let activeStepId: string | undefined;
  const agents = createInvestigationAgents(runtimeConfig, backend, claim, run, signal, () => activeStepId);
  const snapshot = run.input_snapshot as { requirements?: Array<{ id: string; version: number }> } | undefined;
  if (run.recovery_count && snapshot) {
    const fresh = await backend.context(claim);
    const versions = (rows: Array<{ id: string; version: number }> = []) => rows.map(row => `${row.id}:${row.version}`).sort().join("|");
    if (versions(snapshot.requirements) !== versions(fresh.requirements) ||
        (run.source_revision && run.source_revision !== sourceRevision) ||
        (run.source_tree_hash && run.source_tree_hash !== treeHash)) throw new Error("Recovered checkpoint is incompatible with current source or requirements");
  }
  let sequence = 0;
  let contextSnapshot: any;
  const stage = <T extends object>(key: string, agentName: string, action: () => Promise<T>) => task(key, async () => {
    const currentStage = key.startsWith("context") ? "CONTEXT_LOADING" :
      key.startsWith("triage") ? "TRIAGE" : key.startsWith("investigate") ? "INVESTIGATION" : "VERIFICATION";
    await backend.patchRun(claim, run, { status: "RUNNING", current_stage: currentStage });
    const step = await backend.createStep(claim, run, {
      step_key: key, sequence_number: ++sequence, agent_name: agentName,
      step_type: agentName === "SYSTEM" ? "VALIDATION" : "AGENT_EXECUTION", status: "RUNNING",
      input_summary: { stage: key },
    });
    activeStepId = step.id;
    try {
      const result = await action();
      await backend.patchStep(claim, step.id, { status: "COMPLETED", output_summary: result });
      return result;
    } catch (error) {
      await backend.patchStep(claim, step.id, { status: "FAILED", output_summary: { error: error instanceof Error ? error.message : "stage failed" } });
      throw error;
    } finally {
      activeStepId = undefined;
    }
  });
  const contextTask = stage("context-v1", "SYSTEM", async () => backend.context(claim));
  const triageTask = stage("triage-v1", "TRIAGE_AGENT", async () => {
    const value = await agents.triage(contextSnapshot);
    const applicable = new Set<string>((contextSnapshot.requirements ?? []).map((item: { id: string }) => item.id));
    if ([...value.relevant_requirement_ids, ...value.conflicting_requirement_ids].some(id => !applicable.has(id))) {
      throw new Error("Triage referenced an inapplicable requirement");
    }
    return value;
  });
  const investigateTask = stage("investigate-v1", "INVESTIGATION_AGENT", async () => {
    return agents.investigate({ context: contextSnapshot, source_revision: sourceRevision, allowed_tests: runtimeConfig.allowedTests });
  });
  const verifyTask = stage("verify-v1", "VERIFICATION_AGENT", async () => {
    const evidence = await backend.listEvidence(claim, run);
    return agents.verify({ evidence, source_revision: sourceRevision });
  });
  const finalizeTask = task("finalize-v1", async (outcome: string, details: object) => {
    const triage = "triage" in details ? details.triage as { clarification_questions?: string[] } : undefined;
    await backend.patchRun(claim, run, { status: "COMPLETED", current_stage: "FINISHED",
      result: { outcome, ...details, clarification_question: outcome === "AWAITING_CLARIFICATION" ? triage?.clarification_questions?.[0] : undefined } });
    await backend.complete(claim, { agent_run_id: run.id, outcome });
    return { outcome };
  });
  const flow = entrypoint({ name: "promisegate-investigation-v1", journal, stateJournal: journal }, async () => {
    contextSnapshot = await contextTask();
    const triage = await triageTask();
    const route = routeTriage(triage);
    if (route !== "INVESTIGATE") return finalizeTask(route, { triage });
    if (contextSnapshot.project?.execution_policy === "BUG_FIX_ONLY" &&
        triage.classification === "SUSPECTED_BUG" && triage.relevant_requirement_ids.length === 0) {
      return finalizeTask("REQUIREMENT_NOT_DEFINED", { triage, limitation: "No approved requirement governs the requested behavior" });
    }
    if (!sourceRevision || runtimeConfig.allowedTests.length === 0) {
      return finalizeTask("ESCALATED", { triage, limitation: "MiniERP source or approved reproduction tests unavailable" });
    }
    const investigation = await investigateTask();
    const evidence = await backend.listEvidence(claim, run);
    const observed = new Set(evidence.map(item => item.id));
    if (investigation.evidence_ids.some(id => !observed.has(id))) throw new Error("Investigation cited unknown evidence");
    const verification = await verifyTask();
    validateEvidence(investigation, verification, observed);
    const realFailure = evidence.some(item => {
      const exit = item.exit_code ?? item.actual_result?.exit_code;
      return item.evidence_type === "TEST_FAILURE" && typeof exit === "number" && exit !== 0 &&
        item.actual_result?.infrastructure_failure === false && item.actual_result?.timed_out === false &&
        item.source_revision === sourceRevision;
    });
    const ready = contextSnapshot.project?.execution_policy === "BUG_FIX_ONLY" &&
      triage.classification === "SUSPECTED_BUG" && triage.relevant_requirement_ids.length > 0 &&
      verification.recommended_action === "READY_FOR_REPAIR" && realFailure;
    let outcome = investigation.reproduction_status === "NOT_REPRODUCED" ? "NOT_REPRODUCED" : "ESCALATED";
    let gate: { decision: string; id: string; blocking_reasons: string[] } | undefined;
    let repair: { id: string; status: string } | undefined;
    if (ready) {
      const rootCause = investigation.suspected_root_cause;
      const scope = {
        source_paths: rootCause.file_paths,
        proposed_strategy: investigation.proposed_repair_strategy,
        requirement_ids: investigation.affected_requirement_ids.length ? investigation.affected_requirement_ids : triage.relevant_requirement_ids,
        expected_behavior: investigation.expected_behavior,
        observed_behavior: investigation.observed_behavior,
        protected_test_ids: investigation.recommended_regression_test_ids,
        policy: "BUG_FIX_ONLY",
      };
      gate = await backend.authorizeRepair(claim, run, { repair_scope: scope });
      if (gate.decision === "PASSED") {
        repair = await backend.createRepair(claim, run, gate.id, scope);
        const repairResult = await dispatchRepair({
          config: runtimeConfig, backend, claim, run, repair, scope: { ...scope, pre_repair_gate_id: gate.id,
            target_test_selector: runtimeConfig.allowedTests[0], protected_test_selectors: runtimeConfig.allowedTests.slice(1) },
          testExecutor: (workspace, selector, testSignal) => runApprovedTest({ ...runtimeConfig, targetRepoPath: workspace.path, workingDirectory: workspace.path }, selector, testSignal),
          sonar: (workspace, treeHash, sonarSignal) => runSonarQualityGate(runtimeConfig.sonarqubeScanner, workspace, treeHash, sonarSignal),
          signal,
        });
        outcome = repairResult.status === "COMPLETED" || repairResult.status === "READY_FOR_PR" ? "REPAIR_COMPLETED" : "REPAIR_BLOCKED";
      } else {
        outcome = "REPAIR_BLOCKED";
      }
    }
    return finalizeTask(outcome, { triage, investigation, verification, gate, repair, evidence_ids: [...observed] });
  });
  await backend.patchRun(claim, run, { status: "RUNNING", current_stage: "CONTEXT_LOADING" });
  await flow.invoke(null, { threadId: run.id, signal, orgId: claim.ticket_id, workspaceId: run.id });
  return backend.latestRun(claim);
}
