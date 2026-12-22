import { gitExecutable } from "./git.js";
import { spawn } from "node:child_process";
import { access, mkdir, readFile } from "node:fs/promises";
import { dirname } from "node:path";
import { SqliteOmegaDurableTaskJournalStore, entrypoint, task } from "@future-agi/omega-core";
import type { BackendClient, Claim, Run, Evidence } from "./backend.js";
import type { WorkerConfig } from "./config.js";
import { createInvestigationAgents } from "./agents.js";
import { routeTriage, validateEvidence } from "./schemas.js";
import { ProviderResilienceError } from "./provider-resilience.js";
import { sourceTreeHash } from "./tree-hash.js";
import { resolveProjectRuntime } from "./runtime.js";
import { listSource, runApprovedTest, safePath } from "./safety.js";
import { githubPublisher } from "./repair/github.js";
import { dispatchRepair, publishRepair } from "./repair/dispatcher.js";
import { runSonarQualityGate } from "./repair/sonar.js";

export function reproductionSelector(tests: string[], moduleName: string, title: string) {
  const words = new Set((moduleName + " " + title).toLowerCase().split(/[^a-z0-9]+/).map(word => word.replace(/s$/, "")));
  const matches = tests.filter(path => path.includes("/reproduction/") &&
    path.split("/").at(-1)?.split(/[_.-]/).some(word =>
      word.length >= 4 && !["test", "defect"].includes(word) && words.has(word.toLowerCase().replace(/s$/, ""))));
  return matches.length === 1 ? matches[0] : undefined;
}

export async function revision(config: WorkerConfig): Promise<string | undefined> {
  try {
    await access(config.targetRepoPath);
    const child = spawn(gitExecutable, ["-C", config.targetRepoPath, "rev-parse", "HEAD"], {
      shell: false, windowsHide: true, env: { SystemRoot: process.env.SystemRoot },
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

function verifiedFailure(result: any, evidence: Evidence[], revision?: string) {
  return evidence.find(item => item.evidence_type === "TEST_FAILURE" && item.exit_code === 1 &&
    item.actual_result?.infrastructure_failure === false && item.actual_result?.timed_out === false &&
    item.source_revision === revision && result?.investigation?.evidence_ids?.includes(item.id) &&
    result?.verification?.validated_evidence_ids?.includes(item.id) &&
    !result.verification.rejected_evidence_ids?.includes(item.id));
}

export async function executeInvestigation(config: WorkerConfig, backend: BackendClient, claim: Claim,
  journal: SqliteOmegaDurableTaskJournalStore, signal: AbortSignal) {
  const initialContext = await backend.context(claim);
  const runtimeConfig = await resolveProjectRuntime(config, initialContext);
  const sourceRevision = await revision(runtimeConfig);
  const repository = initialContext.repository;
  const repo = process.env.PROMISEGATE_REPAIR_REPO;
  const repairEnabled = Boolean(config.allowIsolatedRepair && config.tirionExecutable &&
    repository?.provider === "GITHUB" && repo && repository.repository_url === "https://github.com/" + repo &&
    !/minierp/i.test(repo) && !/minierp/i.test(runtimeConfig.targetRepoPath));
  const pullRequest = repairEnabled && config.allowAutonomousPrCreation ? githubPublisher({
    repo: repo!, base: repository.default_branch, baseline: sourceRevision ?? "",
    checkout: runtimeConfig.targetRepoPath, token: process.env.PROMISEGATE_GITHUB_TOKEN ?? "",
  }) : undefined;
  const treeHash = await sourceTreeHash(runtimeConfig);
  const run = await backend.createRun(claim, sourceRevision, treeHash, runtimeConfig.model.split(":")[0], runtimeConfig.model);
  if (run.status === "COMPLETED") {
    if (!repairEnabled) {
      await backend.complete(claim, { agent_run_id: run.id, outcome: run.result?.outcome ?? "ALREADY_FINALIZED" });
      return run;
    }
    if (run.source_revision !== sourceRevision || run.source_tree_hash !== treeHash) throw new Error("Repair baseline changed");
    const resumable = await backend.resumableRepairs(claim);
    for (const repair of resumable) {
      if (repair.status === "READY_FOR_PR") {
        if (pullRequest && repair.candidate_revision) {
          await publishRepair({ backend, claim, repair, pullRequest, signal }, repair.candidate_revision);
        }
        continue;
      }
      const failure = verifiedFailure(run.result, await backend.listEvidence(claim, run), sourceRevision);
      if (!failure?.source_reference) throw new Error("No verified failing selector");
      await dispatchRepair({
        config: runtimeConfig, backend, claim, run, repair, pullRequest,
        scope: { ...(repair.repair_scope as Record<string, unknown>), failure, pre_repair_gate_id: repair.pre_repair_gate_id, target_test_selector: failure.source_reference, protected_test_selectors: runtimeConfig.allowedTests.filter(path => path !== failure.source_reference?.split("::")[0]) },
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
    const versions = (rows: Array<{ id: string; version: number }> = []) => rows.map(row => `${row.id}:${row.version}`).sort((a, b) => a.localeCompare(b, "en")).join("|");
    if (versions(snapshot.requirements) !== versions(fresh.requirements) ||
        (run.source_revision && run.source_revision !== sourceRevision) ||
        (run.source_tree_hash && run.source_tree_hash !== treeHash)) throw new Error("Recovered checkpoint is incompatible with current source or requirements");
  }

  let contextSnapshot: any;
  const stage = <T extends object>(key: string, agentName: string, action: () => Promise<T>) => task(key, async () => {
    const currentStage = key.startsWith("context") ? "CONTEXT_LOADING" :
      key.startsWith("triage") ? "TRIAGE" : key.startsWith("investigate") ? "INVESTIGATION" : "VERIFICATION";
    await backend.patchRun(claim, run, { status: "RUNNING", current_stage: currentStage });
    const step = await backend.createStep(claim, run, {
      step_key: key, sequence_number: ["context-v1", "triage-v1", "investigate-v1", "verify-v1"].indexOf(key) + 1, attempt_number: claim.attempt_count, agent_name: agentName,
      step_type: agentName === "SYSTEM" ? "VALIDATION" : "AGENT_EXECUTION", status: "RUNNING",
      input_summary: { stage: key },
    });
    activeStepId = step.id;
    try {
      const started = Date.now();
      const result = await action();
      await backend.patchStep(claim, step.id, { status: "COMPLETED", duration_ms: Date.now() - started, output_summary: result });
      return result;
    } catch (error) {
      await backend.patchStep(claim, step.id, { status: "FAILED", output_summary: { error: error instanceof ProviderResilienceError ? error.message : "stage failed" } });
      throw error;
    } finally {
      activeStepId = undefined;
    }
  });
  const contextTask = stage("context-v1", "SYSTEM", async () => backend.context(claim));
  const triageTask = stage("triage-v1", "TRIAGE_AGENT", async () => {
    const { ticket, requirements, messages, project } = contextSnapshot;
    const value = await agents.triage({ ticket, requirements, messages, policy: project.execution_policy });
    const applicable = new Set<string>((contextSnapshot.requirements ?? []).map((item: { id: string }) => item.id));
    if ([...value.relevant_requirement_ids, ...value.conflicting_requirement_ids].some(id => !applicable.has(id))) {
      throw new Error("Triage referenced an inapplicable requirement");
    }
    return value;
  });
  const investigateTask = stage("investigate-v1", "INVESTIGATION_AGENT", async () => {
    const sources = (await listSource(runtimeConfig)).filter(path =>
      runtimeConfig.allowedSourceRoots.some(root => path.startsWith(root + "/")));
    const { ticket, requirements, test_cases } = contextSnapshot;
    const selector = reproductionSelector(runtimeConfig.allowedTests, ticket.affected_module ?? "", ticket.title);
    const reproduction = selector ? await agents.reproduce(selector) : undefined;
    const source = [];
    if (selector?.endsWith(".py")) {
      const testCode = await readFile(await safePath(runtimeConfig.targetRepoPath, selector), "utf8");
      for (const match of testCode.matchAll(/^from ([a-zA-Z_][a-zA-Z0-9_.]*) import /gm)) {
        const path = match[1].replaceAll(".", "/") + ".py";
        if (sources.includes(path)) source.push(await agents.inspectSource(path));
        if (source.length === 2) break;
      }
    }
    if (selector?.endsWith(".js") && sources.length === 1) {
      source.push(await agents.inspectSource(sources[0]));
    }
    const input = { reproduction, source, ticket, requirements, test_cases, source_revision: sourceRevision,
      allowed_tests: runtimeConfig.allowedTests, source_paths: sources };
    const assessment = await agents.investigate(input);
    if (reproduction && !assessment.evidence_ids.includes(reproduction.evidence_id)) {
      // One bounded reconciliation. Never turn an assertion failure into a model verdict.
      return agents.investigate({ ...input, feedback: "You omitted the recorded test. Evaluate its actual output, cite the evidence_id, and explain whether the assertion reproduces the reported behavior." });
    }
    return assessment;
  });
  const verifyTask = stage("verify-v1", "VERIFICATION_AGENT", async () => {
    const evidence = await backend.listEvidence(claim, run);
    const input = { ticket: contextSnapshot.ticket, requirements: contextSnapshot.requirements,
      test_cases: contextSnapshot.test_cases, evidence, source_revision: sourceRevision };
    const first = await agents.verify(input);
    if (first.reproduction_confirmed && first.recommended_action !== "READY_FOR_REPAIR" &&
      evidence.some(item => item.evidence_type === "SOURCE_CODE_REFERENCE")) {
      return agents.verify({ ...input, feedback: "Bounded reconciliation. The approved test evidence reproduces the reported behavior and a source-code reference is present. Inspect that supplied source reference, cite the exact evidence IDs, and return READY_FOR_REPAIR when the requirement, failing assertion and source path agree. Do not request another test." });
    }
    return first;
  });
  const finalizeTask = task("finalize-v1", async (outcome: string, details: object) => {
    const triage = "triage" in details ? details.triage as { clarification_questions?: string[] } : undefined;
    await backend.patchRun(claim, run, { status: "COMPLETED", current_stage: "FINISHED",
      result: { outcome, ...details, clarification_question: outcome === "AWAITING_CLARIFICATION" ? triage?.clarification_questions?.[0] : undefined } });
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
      return finalizeTask("ESCALATED", { triage, limitation: "Project source or approved reproduction tests unavailable" });
    }
    const investigation = await investigateTask();
    const evidence = await backend.listEvidence(claim, run);
    const observed = new Set(evidence.map(item => item.id));
    if (investigation.evidence_ids.some(id => !observed.has(id))) throw new Error("Investigation cited unknown evidence");
    const verification = await verifyTask();
    const referenced = await backend.listEvidence(claim, run);
    if (verification.recommended_action === "READY_FOR_REPAIR" && investigation.reproduction_status !== "REPRODUCED") {
      return finalizeTask("ESCALATED", { triage, investigation, verification, limitation: "Conflicting reproduction assessments" });
    }
    validateEvidence(investigation, verification, new Set(referenced.map(item => item.id)));
    const failure = verifiedFailure({ investigation, verification }, evidence, sourceRevision);
    const ready = contextSnapshot.project?.execution_policy === "BUG_FIX_ONLY" &&
      triage.classification === "SUSPECTED_BUG" && triage.relevant_requirement_ids.length > 0 &&
      verification.recommended_action === "READY_FOR_REPAIR" && failure?.source_reference;
    let outcome = investigation.reproduction_status === "NOT_REPRODUCED" ? "NOT_REPRODUCED" : "ESCALATED";
    let gate: { decision: string; id: string; blocking_reasons: string[] } | undefined;
    let repair: { id: string; status: string } | undefined;
    if (ready && failure) {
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
      await backend.patchRun(claim, run, { status: "COMPLETED", current_stage: "FINISHED",
        result: { outcome: "VERIFIED", triage, investigation, verification, evidence_ids: [...observed] } });
      gate = await backend.authorizeRepair(claim, run, scope);
      if (gate.decision === "PASSED" && repairEnabled) {
        repair = await backend.createRepair(claim, run, gate.id, scope);
        const repairResult = await dispatchRepair({
          config: runtimeConfig, backend, claim, run, repair, pullRequest, scope: { ...scope, failure, pre_repair_gate_id: gate.id,
            target_test_selector: failure.source_reference, protected_test_selectors: runtimeConfig.allowedTests.filter(path => path !== failure.source_reference?.split("::")[0]) },
          testExecutor: (workspace, selector, testSignal) => runApprovedTest({ ...runtimeConfig, targetRepoPath: workspace.path, workingDirectory: workspace.path }, selector, testSignal),
          sonar: (workspace, treeHash, sonarSignal) => runSonarQualityGate(runtimeConfig.sonarqubeScanner, workspace, treeHash, sonarSignal),
          signal,
        });
        outcome = repairResult.pullRequest ? "PR_CREATED" : repairResult.status === "COMPLETED" ? "REPAIR_COMPLETED" : "REPAIR_BLOCKED";
      } else {
        outcome = gate.decision === "PASSED" ? "REPAIR_AUTHORIZED" : "REPAIR_BLOCKED";
      }
      return { outcome, gate_id: gate.id, repair_id: repair?.id };
    }
    return finalizeTask(outcome, { triage, investigation, verification, gate, repair, evidence_ids: [...observed] });
  });
  await backend.patchRun(claim, run, { status: "RUNNING", current_stage: "CONTEXT_LOADING" });
  const result = await flow.invoke(null, { threadId: run.id, signal, orgId: claim.ticket_id, workspaceId: run.id });
  // Completing the job revokes the lease required to read its final run.
  const finished = await backend.latestRun(claim);
  await backend.complete(claim, { agent_run_id: run.id, ...result });
  return finished;
}
