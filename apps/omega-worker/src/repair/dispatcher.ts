import { gitExecutable } from "../git.js";
import { createHash } from "node:crypto";
import { spawn } from "node:child_process";
import type { WorkerConfig } from "../config.js";
import type { BackendClient, Claim, Run } from "../backend.js";
import { createCandidateWorkspace, removeCandidateWorkspace, type CandidateWorkspace } from "./workspace-manager.js";
import { runTirion, type TirionResult } from "./tirion-runner.js";
import { buildRepairPrompt } from "./repair-prompt.js";
import { validateDiff, type DiffSummary } from "./diff-validator.js";

export type RepairExecutor = { name: string; version: string; execute(workspace: CandidateWorkspace, prompt: string, signal: AbortSignal): Promise<TirionResult> };
export type TestExecutor = (workspace: CandidateWorkspace, selector: string, signal: AbortSignal) => Promise<{ selector: string; exit_code: number | null; stdout: string; stderr: string; timed_out: boolean; infrastructure_failure: boolean; duration_ms: number }>;
export type SonarAdapter = (workspace: CandidateWorkspace, sourceTreeHash: string, signal: AbortSignal) => Promise<"PASSED" | "FAILED" | "PENDING" | "UNAVAILABLE" | "NOT_EXECUTED">;
export type PullRequestAdapter = ((input: { branch: string; title: string; body: string; candidateRevision: string }, signal: AbortSignal) => Promise<{ number: number; url: string }>) & {
  findExisting?: (input: { branch: string; candidateRevision: string }, signal: AbortSignal) => Promise<{ number: number; url: string } | undefined>;
};

export const tirionExecutor = (config: WorkerConfig): RepairExecutor => ({
  name: "tirion", version: "0.5.0.983", execute: (workspace, prompt, signal) => runTirion(config, workspace.path, prompt, signal),
});

export function deterministicExecutor(edit: (workspace: CandidateWorkspace) => Promise<void>): RepairExecutor {
  return { name: "test-fixture", version: "fixture", execute: async workspace => { await edit(workspace); return { exitCode: 0, stdout: "fixture executor", stderr: "", durationMs: 0, promptHash: createHash("sha256").update("fixture").digest("hex") }; } };
}

/** Test-only subprocess fixture; production dispatch uses tirionExecutor instead. */
export function deterministicSubprocessExecutor(executable: string, args: string[] = []): RepairExecutor {
  return { name: "test-subprocess-fixture", version: "fixture", execute: async workspace => {
    const started = Date.now();
    const child = spawn(executable, args, { cwd: workspace.path, shell: false, windowsHide: true });
    let stdout = ""; let stderr = "";
    child.stdout.on("data", (chunk: Buffer) => { stdout += chunk.toString("utf8").slice(0, 65536); });
    child.stderr.on("data", (chunk: Buffer) => { stderr += chunk.toString("utf8").slice(0, 65536); });
    const exitCode = await new Promise<number | null>((resolve) => { child.on("error", () => resolve(null)); child.on("close", value => resolve(value)); });
    return { exitCode, stdout, stderr, durationMs: Date.now() - started, promptHash: createHash("sha256").update(`${executable}:${args.join(" ")}`).digest("hex") };
  } };
}

async function git(root: string, args: string[], signal: AbortSignal): Promise<string> {
  const child = spawn(gitExecutable, ["-C", root, ...args], { shell: false, windowsHide: true, signal, env: { SystemRoot: process.env.SystemRoot } });
  let output = ""; let error = "";
  child.stdout.on("data", (chunk: Buffer) => { output += chunk.toString("utf8").slice(0, 100000); });
  child.stderr.on("data", (chunk: Buffer) => { error += chunk.toString("utf8").slice(0, 4000); });
  const code = await new Promise<number>((done, reject) => { child.on("error", reject); child.on("close", value => done(value ?? 1)); });
  if (code !== 0) throw new Error(`git ${args[0]} failed: ${error.slice(0, 500)}`); return output.trim();
}

export async function dispatchRepair(input: { config: WorkerConfig; backend: BackendClient; claim: Claim; run: Run; repair: { id: string; status: string; repair_attempt?: number }; scope: any; executor?: RepairExecutor; testExecutor: TestExecutor; sonar: SonarAdapter; pullRequest?: PullRequestAdapter; signal: AbortSignal }): Promise<{ status: string; diff: DiffSummary; target: unknown; protected: unknown[]; sonar: string; pullRequest?: { number: number; url: string } }> {
  if (["COMPLETED", "READY_FOR_PR", "REJECTED", "FAILED"].includes(input.repair.status)) {
    return { status: input.repair.status, diff: { modified: [], unauthorized: [], protected: [], valid: false }, target: null, protected: [], sonar: "NOT_EXECUTED" };
  }
  const attemptNumber = (input.repair.repair_attempt ?? 0) + 1;
  if (attemptNumber > input.config.repairMaxAttempts) {
    return { status: "FAILED", diff: { modified: [], unauthorized: [], protected: [], valid: false }, target: null, protected: [], sonar: "NOT_EXECUTED" };
  }
  if (!input.executor && !input.config.allowIsolatedRepair) throw new Error("Isolated repair disabled");
  if (await git(input.config.targetRepoPath, ["rev-parse", "--show-prefix"], input.signal)) {
    throw new Error("Repair requires a standalone registered Git checkout");
  }
  const executor = input.executor ?? tirionExecutor(input.config);
  const branch = `promisegate/repair/${input.repair.id}`;
  const workspace = await createCandidateWorkspace(input.config, input.run.source_revision ?? "", branch);
  try {
    const snapshot = input.run.input_snapshot as { ticket?: { description?: string }; requirements?: unknown[] } | undefined;
    const prompt = buildRepairPrompt({ project: String(input.run.project_id ?? "authorized-project"), ticket: snapshot?.ticket?.description ?? input.scope.observed_behavior, requirements: snapshot?.requirements ?? [], expected: input.scope.expected_behavior, observed: input.scope.observed_behavior, sourcePaths: input.scope.source_paths, evidence: { baseline: workspace.baselineRevision, failure: input.scope.failure }, strategy: input.scope.proposed_strategy, protectedPaths: input.config.protectedPaths, tests: input.scope.protected_test_selectors ?? [] });
    let attempt: TirionResult;
    try {
      attempt = await executor.execute(workspace, prompt, input.signal);
    } catch (error) {
      attempt = { exitCode: null, stdout: "", stderr: error instanceof Error ? error.message : "repair executor failed", durationMs: 0, promptHash: createHash("sha256").update(prompt).digest("hex") };
    }
    const record = async (status: string, modified: string[], error_code?: string) => {
      await input.backend.recordRepairAttempt?.(input.claim, input.repair.id, {
        attempt_number: attemptNumber, status, prompt_hash: attempt.promptHash,
        coding_agent_exit_code: attempt.exitCode, execution_duration_ms: attempt.durationMs,
        changed_file_summary: { modified }, error_code,
      });
    };
    if (attempt.exitCode !== 0) {
      await record("FAILED", [], "TIRION_FAILED");
      return { status: "FAILED", diff: { modified: [], unauthorized: [], protected: [], valid: false }, target: null, protected: [], sonar: "NOT_EXECUTED" };
    }
    const trackedNames = (await git(workspace.path, ["diff", "--name-only", "--no-renames", workspace.baselineRevision, "--"], input.signal)).split(/\r?\n/).filter(Boolean);
    const statusNames = (await git(workspace.path, ["status", "--porcelain=v1", "--untracked-files=all"], input.signal)).split(/\r?\n/).filter(line => line.startsWith("?? ")).map(line => line.slice(3).trim()).filter(Boolean);
    const names = [...new Set([...trackedNames, ...statusNames])];
    const diff = validateDiff(names, input.scope.source_paths, input.config.protectedPaths);
    const valid = diff.valid && !statusNames.length && names.length > 0 &&
      await git(workspace.path, ["rev-parse", "HEAD"], input.signal) === workspace.baselineRevision;
    const targetSelector = input.scope.target_test_selector;
    if (!valid || !targetSelector) {
      const status = valid ? "INSUFFICIENT_EVIDENCE" : "REJECTED";
      await record("REJECTED", diff.modified, valid ? "MISSING_SELECTOR" : "INVALID_DIFF");
      return { status, diff: { ...diff, valid }, target: null, protected: [], sonar: "NOT_EXECUTED" };
    }
    await record("TESTING", diff.modified);
    const target = await input.testExecutor(workspace, targetSelector, input.signal);
    const protectedResults = [];
    for (const selector of input.scope.protected_test_selectors ?? []) protectedResults.push(await input.testExecutor(workspace, selector, input.signal));
    // Investigation runs are immutable. Persist candidate tests with the POST_REPAIR evaluation.
    const candidateRevision = await git(workspace.path, ["rev-parse", "HEAD"], input.signal);
    const treeMaterial = [await git(workspace.path, ["ls-files", "-s"], input.signal), await git(workspace.path, ["diff", "--binary", "--no-ext-diff"], input.signal), await git(workspace.path, ["status", "--porcelain=v1", "--untracked-files=all"], input.signal)].join("\n");
    const treeHash = createHash("sha256").update(treeMaterial).digest("hex");
    const candidateIdentity = createHash("sha256").update(`${candidateRevision}:${treeHash}`).digest("hex");
    const sonar = await input.sonar(workspace, treeHash, input.signal);
    const gate = await input.backend.evaluateCandidate(input.claim, input.run, input.repair.id, { pre_repair_evaluation_id: input.scope.pre_repair_gate_id, candidate_reference: workspace.path, candidate_revision: candidateIdentity, candidate_source_tree_hash: treeHash, modified_paths: diff.modified, protected_path_hashes: {}, target_test: target, protected_tests: Object.fromEntries(protectedResults.map(item => [item.selector, item])), sonarqube_status: sonar, sonarqube_source_identity: treeHash });
    if (gate?.decision !== "PASSED") return { status: "REJECTED", diff, target, protected: protectedResults, sonar };
    let pullRequest;
    if (input.config.allowAutonomousPrCreation && input.pullRequest && sonar === "PASSED") {
      pullRequest = await input.pullRequest.findExisting?.({ branch, candidateRevision }, input.signal);
      if (!pullRequest) pullRequest = await input.pullRequest({ branch, title: `PromiseGate repair ${input.repair.id}`, body: "Automated candidate; human review required.", candidateRevision }, input.signal);
      if (pullRequest && input.backend.recordPullRequest) await input.backend.recordPullRequest(input.claim, input.repair.id, { branch, candidate_revision: candidateIdentity, number: pullRequest.number, url: pullRequest.url });
    }
    return { status: pullRequest ? "READY_FOR_PR" : "COMPLETED", diff, target, protected: protectedResults, sonar, pullRequest };
  } finally { await removeCandidateWorkspace(input.config, workspace); }
}
