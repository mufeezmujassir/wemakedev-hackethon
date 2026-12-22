import { randomUUID } from "node:crypto";
import { mkdtemp, mkdir, rm, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { SqliteOmegaDurableTaskJournalStore, entrypoint, task } from "@future-agi/omega-core";
import { afterEach, expect, test, vi } from "vitest";
import { reproductionSelector } from "../src/workflow.js";
import { BackendClient } from "../src/backend.js";
import { loadConfig, projectRoot } from "../src/config.js";
import { assertContained, readSource, runApprovedTest, safePath } from "../src/safety.js";
import { sourceTreeHash } from "../src/tree-hash.js";
import { resolveProjectRuntime } from "../src/runtime.js";
import { boundedBackoffMs, classifyProviderError, retryAfterMs, withinTokenBudget } from "../src/provider-resilience.js";
import { validateDiff, safeCandidatePath } from "../src/repair/diff-validator.js";
import { routeTriage, triageSchema, validateEvidence } from "../src/schemas.js";

test("only select an unambiguous registered reproduction for a submitted ticket", () => {
  const invoice = "tests/reproduction/test_invoice.py";
  const tests = [invoice, "tests/reproduction/test_stock.py", "tests/protected/test_invoice.py"];
  expect(reproductionSelector(tests, "Invoices", "Incorrect total")).toBe(invoice);
  expect(reproductionSelector(tests, "Invoices", "Stock issue")).toBeUndefined();
  expect(reproductionSelector(tests, "", "../other.py")).toBeUndefined();
});

const temp: string[] = [];
afterEach(async () => { for (const path of temp.splice(0)) await rm(path, { recursive: true, force: true }); });
async function fixture() {
  const parent = join(projectRoot, "data");
  await mkdir(parent, { recursive: true });
  const root = await mkdtemp(join(parent, "promisegate-worker-test-"));
  temp.push(root);
  return root;
}
const uuid = () => randomUUID();
const baseEnv = {
  INTERNAL_API_TOKEN: "test-only-worker-token-minimum-32-characters",
  OMEGA_MODEL_API_KEY: "mock-test-only-not-a-live-key", OMEGA_MODEL: "openai:test-model",
};

test("configuration is root-relative and rejects missing secrets/models", () => {
  expect(join(projectRoot, "apps", "omega-worker", "tests")).toBe(import.meta.dirname);
  expect(loadConfig(baseEnv).targetRepoPath).toBe(join(projectRoot, "examples/MiniERP"));
  expect(loadConfig({ ...baseEnv, BACKEND_URL: "http://127.0.0.1:8000", MODEL_PROVIDER: "openai", MODEL_NAME: "test-model", MODEL_API_KEY: "alias-key", BACKEND_BASE_URL: undefined, OMEGA_MODEL_API_KEY: undefined, LLM_PROVIDER: undefined, LLM_MODEL: undefined }).backendBaseUrl).toBe("http://127.0.0.1:8000");
  expect(() => loadConfig({ OMEGA_MODEL: "echo:test" })).toThrow();
  expect(() => loadConfig({ ...baseEnv, OMEGA_MODEL: "echo:test" })).toThrow();
});

test("classifies provider failures and respects retry-after", () => {
  expect(classifyProviderError({ status: 429, response: { headers: new Headers({ "retry-after": "3" }) }, message: "rate limit" })).toMatchObject({ kind: "RATE_LIMITED", retryAfterMs: 3000 });
  expect(classifyProviderError({ status: 401, message: "invalid api key" }).kind).toBe("INVALID_CREDENTIALS");
  expect(classifyProviderError({ status: 403, message: "forbidden" }).kind).toBe("ACCESS_RESTRICTED");
  expect(classifyProviderError({ code: "ETIMEDOUT", message: "timeout" }).kind).toBe("NETWORK_TIMEOUT");
  expect(retryAfterMs({ "Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT" }, Date.parse("Wed, 21 Oct 2015 07:27:00 GMT"))).toBe(60000);
});

test("provider backoff is bounded and context budgets reject oversized payloads", () => {
  expect(boundedBackoffMs(20, 1000, 5000, 0.5)).toBeLessThanOrEqual(5000);
  expect(withinTokenBudget("a".repeat(404), 100, 100)).toBe(false);
  expect(withinTokenBudget("a".repeat(400), 100, 200)).toBe(true);
});

test("repair diff validation rejects protected and out-of-scope changes", () => {
  const result = validateDiff(["app/orders.py", "tests/test_orders.py", "README.md"], ["app/orders.py"], ["tests", ".env"]);
  expect(result.valid).toBe(false);
  expect(result.protected).toContain("tests/test_orders.py");
  expect(result.unauthorized).toContain("README.md");
  expect(() => safeCandidatePath("C:/repairs/candidate", "../outside.py")).toThrow();
});

test("commercial runtime rejects legacy fallback without trusted project context", async () => {
  await expect(resolveProjectRuntime(loadConfig(baseEnv), {})).rejects.toThrow("Trusted organization, project, repository, and execution profile context is required");
});

test("triage routing rejects contradictory LLM instructions", () => {
  const value = triageSchema.parse({ classification: "SUSPECTED_BUG", summary: "Reported issue", affected_modules: [],
    priority_recommendation: "MEDIUM", relevant_requirement_ids: [], conflicting_requirement_ids: [],
    missing_information: [], clarification_questions: [], investigation_plan: [], decision_summary: "Investigate", recommended_action: "INVESTIGATE" });
  expect(routeTriage(value)).toBe("INVESTIGATE");
  expect(routeTriage({ ...value, classification: "FEATURE_REQUEST" })).toBe("ESCALATED");
  expect(routeTriage({ ...value, classification: "FEATURE_REQUEST", recommended_action: "HUMAN_REVIEW" })).toBe("FEATURE_NOT_AUTHORIZED");
  expect(routeTriage({ ...value, classification: "REQUIREMENT_CONFLICT", conflicting_requirement_ids: [uuid()], recommended_action: "HUMAN_REVIEW" })).toBe("REQUIREMENT_CHANGE_BLOCKED");
  expect(() => triageSchema.parse({ ...value, classification: "FABRICATED" })).toThrow();
});

test("untrusted or fabricated evidence cannot authorize repair", () => {
  const investigation = { reproduction_status: "REPRODUCED", summary: "reported", reproduction_steps: [], expected_behavior: "a",
    observed_behavior: "b", evidence_ids: [uuid()], suspected_root_cause: { description: "possible", file_paths: [], function_names: [], evidence_ids: [] },
    potentially_affected_tenant_ids: [], affected_requirement_ids: [], recommended_regression_test_ids: [], proposed_repair_strategy: "review", limitations: [] } as const;
  const verification = { verification_status: "VERIFIED", reproduction_confirmed: true, root_cause_assessment: "possible",
    validated_evidence_ids: [...investigation.evidence_ids], rejected_evidence_ids: [], customer_impacts: [], required_regression_test_ids: [],
    unresolved_questions: [], decision_summary: "review", recommended_action: "READY_FOR_REPAIR" } as const;
  expect(() => validateEvidence(investigation as any, verification as any, new Set())).toThrow();
});

test("source reads block traversal, secrets and resolved-path escape", async () => {
  const root = await fixture();
  await mkdir(join(root, "app"));
  await writeFile(join(root, "app", "good.py"), "stock = 1\n");
  await writeFile(join(root, "other.py"), "out_of_scope = true\n");
  await writeFile(join(root, ".env"), "SECRET=hidden\n");
  const config = { ...loadConfig(baseEnv), targetRepoPath: root };
  expect(await readSource(config, "app/good.py")).toContain("stock");
  await expect(readSource(config, "other.py")).rejects.toThrow("outside approved profile roots");
  await expect(safePath(root, "../outside.py")).rejects.toThrow();
  await expect(readSource(config, ".env")).rejects.toThrow();
  const outside = await fixture();
  await writeFile(join(outside, "secret.py"), "not-for-agent");
  // realpath resolves a link/junction to this outside target before the same containment check.
  expect(() => assertContained(root, join(outside, "secret.py"))).toThrow("Path not allowed");
});

test("test runner refuses unapproved selectors before spawning", async () => {
  const root = await fixture();
  const config = { ...loadConfig(baseEnv), targetRepoPath: root, allowedTests: ["tests/test_allowed.py"] };
  await expect(runApprovedTest(config, "tests/test_other.py")).rejects.toThrow("not approved");
});

test("source-tree identity is deterministic and excludes credentials and runtime directories", async () => {
  const root = await fixture();
  await mkdir(join(root, "node_modules"));
  await writeFile(join(root, "service.py"), "value = 1\\n");
  await writeFile(join(root, ".env"), "SECRET=not-for-hash\\n");
  await writeFile(join(root, "node_modules", "ignored.js"), "runtime\\n");
  const config = { ...loadConfig(baseEnv), targetRepoPath: root };
  const first = await sourceTreeHash(config);
  const second = await sourceTreeHash(config);
  expect(first).toHaveLength(64);
  expect(first).toBe(second);
  await writeFile(join(root, "service.py"), "value = 2\\n");
  expect(await sourceTreeHash(config)).not.toBe(first);
});

test("Omega SQLite task journal replays a completed stage across restart", async () => {
  const root = await fixture();
  const db = join(root, "omega.sqlite");
  let executions = 0;
  const makeFlow = (journal: SqliteOmegaDurableTaskJournalStore) => {
    const stage = task("triage-stage", async () => { executions += 1; return { actual: "recorded" }; });
    return entrypoint({ name: "worker-recovery-test", journal, stateJournal: journal }, async () => stage());
  };
  const first = await SqliteOmegaDurableTaskJournalStore.open(db);
  try {
    expect(await makeFlow(first).invoke(null, { threadId: "same-run" })).toEqual({ actual: "recorded" });
  } finally { first.close(); }
  const second = await SqliteOmegaDurableTaskJournalStore.open(db);
  try {
    expect(await makeFlow(second).invoke(null, { threadId: "same-run" })).toEqual({ actual: "recorded" });
    expect(executions).toBe(1);
  } finally { second.close(); }
});

test("backend client attaches worker credential and validates claim payload", async () => {
  const config = loadConfig(baseEnv);
  const job = { id: uuid(), ticket_id: uuid(), status: "PENDING", attempt_count: 0, max_attempts: 3 };
  const response = vi.fn(async (_url: unknown, request: RequestInit) => {
    expect((request.headers as Record<string, string>)["X-Internal-Token"]).toBe(config.internalToken);
    return new Response(JSON.stringify({ success: true, data: { ...job, lease_token: uuid(), lease_expires_at: new Date().toISOString(), worker_id: config.workerId } }), { status: 200 });
  });
  expect((await new BackendClient(config, response as typeof fetch).claim(job)).id).toBe(job.id);
  expect(response).toHaveBeenCalledOnce();
});

test("resumable repairs use the current lease and preserve repair identity", async () => {
  const config = loadConfig(baseEnv);
  const claim = { id: uuid(), ticket_id: uuid(), lease_token: uuid(), worker_id: config.workerId, lease_expires_at: new Date().toISOString(), status: "CLAIMED", attempt_count: 1, max_attempts: 3 };
  const transport = vi.fn(async (url: unknown, options: RequestInit) => {
    expect(String(url)).toContain("/internal/repairs/resumable");
    expect((options.headers as Record<string, string>)["X-Lease-Token"]).toBe(claim.lease_token);
    return new Response(JSON.stringify({ success: true, data: [{ id: uuid(), status: "REPAIRING", baseline_revision: "a".repeat(40), pre_repair_gate_id: uuid(), repair_scope: { source_paths: ["app/orders.py"] } }] }), { status: 200 });
  });
  const repairs = await new BackendClient(config, transport as typeof fetch).resumableRepairs(claim);
  expect(repairs[0].repair_scope).toMatchObject({ source_paths: ["app/orders.py"] });
});

test("job context read is fenced by worker and lease headers", async () => {
  const config = loadConfig(baseEnv);
  const claim = { id: uuid(), ticket_id: uuid(), lease_token: uuid(), worker_id: config.workerId,
    lease_expires_at: new Date().toISOString(), status: "CLAIMED", attempt_count: 1, max_attempts: 3 };
  const transport = vi.fn(async (_url: unknown, options: RequestInit) => {
    const headers = options.headers as Record<string, string>;
    expect(headers["X-Worker-ID"]).toBe(config.workerId);
    expect(headers["X-Lease-Token"]).toBe(claim.lease_token);
    return new Response(JSON.stringify({ success: true, data: { ticket: { id: claim.ticket_id } } }), { status: 200 });
  });
  expect((await new BackendClient(config, transport as typeof fetch).context(claim)).ticket.id).toBe(claim.ticket_id);
});

test("context, transport and schema failures remain distinct", () => {
  expect(classifyProviderError({status: 413}).kind).toBe("CONTEXT_TOO_LARGE");
  expect(classifyProviderError({status: 400, message: "response validation failed"}).kind).toBe("INVALID_OUTPUT");
  expect(classifyProviderError({code: "EAI_AGAIN"}).kind).toBe("TEMPORARY_OUTAGE");
  expect(classifyProviderError(new Error("invalid JSON schema")).kind).toBe("INVALID_OUTPUT");
  expect(loadConfig(baseEnv).allowIsolatedRepair).toBe(false);
});

test("registered GitHub checkout requires matching origin, branch and clean files", async () => {
  const { execFileSync } = await import("node:child_process");
  const root = await fixture();
  const repo = join(root, "billing");
  await mkdir(join(repo, "tests"), { recursive: true });
  const git = (...args: string[]) => execFileSync("git", ["-C", repo, ...args]);
  git("init", "-q", "-b", "main");
  git("remote", "add", "origin", "https://github.com/example/billing.git");
  await writeFile(join(repo, "tests", "total.test.js"), "import 'node:test';");
  git("add", ".");
  git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture");
  const config = { ...loadConfig(baseEnv), workspaceRoot: root, projectRoot: root };
  const context = {
    project: { id: uuid(), execution_policy: "BUG_FIX_ONLY" },
    repository: { id: uuid(), provider: "GITHUB", repository_url: "https://github.com/example/billing",
      workspace_reference: "billing", default_branch: "main", status: "ACTIVE" },
    execution_profile: { id: uuid(), profile_version: 1, runner_type: "NPM_TEST" as const,
      executable_reference: "node", working_directory: "billing", approved_test_roots: ["tests"],
      allowed_source_roots: ["src"], protected_paths: ["tests"], timeout_seconds: 15, output_limit_bytes: 4000, status: "ACTIVE" },
  };
  const runtime = await resolveProjectRuntime(config, context);
  expect(runtime.allowedTests).toEqual(["tests/total.test.js"]);
  expect((await runApprovedTest(runtime, runtime.allowedTests[0])).exit_code).toBe(0);
  context.repository.repository_url = "https://github.com/example/other";
  await expect(resolveProjectRuntime(config, context)).rejects.toThrow("GitHub checkout");
  context.repository.repository_url = "https://github.com/example/billing";
  context.repository.default_branch = "other";
  await expect(resolveProjectRuntime(config, context)).rejects.toThrow("GitHub checkout");
  context.repository.default_branch = "main";
  await writeFile(join(repo, "unexpected"), "dirty");
  await expect(resolveProjectRuntime(config, context)).rejects.toThrow("GitHub checkout");
}, 15000);
