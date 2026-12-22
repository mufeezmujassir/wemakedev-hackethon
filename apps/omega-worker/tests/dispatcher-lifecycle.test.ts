import { execFileSync } from "node:child_process";
import { mkdtemp, mkdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, expect, test } from "vitest";
import { loadConfig } from "../src/config.js";
import { deterministicExecutor, deterministicSubprocessExecutor, dispatchRepair } from "../src/repair/dispatcher.js";

const cleanup: string[] = [];
const env = { BACKEND_BASE_URL: "http://127.0.0.1:1", INTERNAL_API_TOKEN: "x".repeat(40), OMEGA_MODEL: "openrouter:test", OMEGA_MODEL_API_KEY: "test-key", OMEGA_ALLOWED_TESTS: "tests" };
afterEach(async () => { while (cleanup.length) await rm(cleanup.pop()!, { recursive: true, force: true }); });

async function setup() {
  const root = await mkdtemp(join(tmpdir(), "promisegate-e2e-"));
  cleanup.push(root);
  const repo = join(root, "repo");
  await mkdir(join(repo, "app"), { recursive: true });
  await mkdir(join(repo, "tests"), { recursive: true });
  await writeFile(join(repo, "app", "invoice.py"), "total = 3700\n");
  await writeFile(join(repo, "tests", "test_invoice.py"), "def test_invoice(): pass\n");
  execFileSync("git", ["init", "-q", repo]);
  execFileSync("git", ["-C", repo, "config", "user.email", "test@example.invalid"]);
  execFileSync("git", ["-C", repo, "config", "user.name", "PromiseGate Test"]);
  execFileSync("git", ["-C", repo, "add", "."]);
  execFileSync("git", ["-C", repo, "commit", "-qm", "baseline"]);
  return { root, repo, baseline: execFileSync("git", ["-C", repo, "rev-parse", "HEAD"], { encoding: "utf8" }).trim() };
}

function input(config: any, repo: string, baseline: string, repair: any = { id: "repair-e2e", status: "AUTHORIZED" }, extra: any = {}) {
  const target = { selector: "tests/test_invoice.py", exit_code: 0, stdout: "pass", stderr: "", timed_out: false, infrastructure_failure: false, duration_ms: 1 };
  const backend = { evaluateCandidate: async () => ({ id: "post", decision: "PASSED" }), recordRepairAttempt: async () => undefined, evidence: async () => undefined, ...extra.backend } as any;
  return { config: { ...config, targetRepoPath: repo, workspaceRoot: config.workspaceRoot, protectedPaths: ["tests", ".env"], allowedSourceRoots: ["app"] }, backend, claim: {} as any, run: { id: "run", job_id: "job", project_id: "project", source_revision: baseline, input_snapshot: {} } as any, repair, scope: { source_paths: ["app/invoice.py"], proposed_strategy: "fix total", expected_behavior: "9600", observed_behavior: "3700", pre_repair_gate_id: "pre", target_test_selector: "tests/test_invoice.py", protected_test_selectors: ["tests/test_invoice.py"] }, testExecutor: async (_workspace: any, selector: string) => ({ ...target, selector, exit_code: extra.exitCode ?? 0 }), sonar: async () => extra.sonar ?? "PASSED", signal: new AbortController().signal };
}

test("coordinated successful lifecycle reaches completion with deterministic executor", async () => {
  const { root, repo, baseline } = await setup();
  const config = { ...loadConfig(env), workspaceRoot: root, repairMaxAttempts: 2 };
  const result = await dispatchRepair({ ...input(config, repo, baseline), executor: deterministicExecutor(async workspace => writeFile(join(workspace.path, "app", "invoice.py"), "total = 9600\n")) });
  expect(result.status).toBe("COMPLETED");
  expect(result.diff.modified).toEqual(["app/invoice.py"]);
});

test("failed target or protected tests and SonarQube failure reject the candidate", async () => {
  const { root, repo, baseline } = await setup();
  const config = { ...loadConfig(env), workspaceRoot: root, repairMaxAttempts: 2 };
  const result = await dispatchRepair({ ...input(config, repo, baseline, { id: "repair-fail", status: "AUTHORIZED" }, { exitCode: 1, sonar: "FAILED", backend: { evaluateCandidate: async () => ({ id: "post", decision: "REJECTED" }) } }), executor: deterministicExecutor(async workspace => writeFile(join(workspace.path, "app", "invoice.py"), "total = 9600\n")) });
  expect(result.status).toBe("REJECTED");
  expect(result.sonar).toBe("FAILED");
});

test("interrupted persisted repair resumes from its recorded attempt", async () => {
  const { root, repo, baseline } = await setup();
  const config = { ...loadConfig(env), workspaceRoot: root, repairMaxAttempts: 2 };
  const result = await dispatchRepair({ ...input(config, repo, baseline, { id: "repair-interrupted", status: "REPAIRING", repair_attempt: 1 }), executor: deterministicExecutor(async workspace => writeFile(join(workspace.path, "app", "invoice.py"), "total = 9600\\n")) });
  expect(result.status).toBe("COMPLETED");
});

test("existing PR is reused and adapter creation is not called twice", async () => {
  const { root, repo, baseline } = await setup();
  const config = { ...loadConfig(env), workspaceRoot: root, repairMaxAttempts: 2, allowAutonomousPrCreation: true };
  let creates = 0;
  const adapter: any = Object.assign(async () => { creates += 1; return { number: 99, url: "https://example.invalid/new" }; }, { findExisting: async () => ({ number: 42, url: "https://example.invalid/existing" }) });
  const result = await dispatchRepair({ ...input(config, repo, baseline), executor: deterministicExecutor(async workspace => writeFile(join(workspace.path, "app", "invoice.py"), "total = 9600\\n")), pullRequest: adapter });
  expect(result.status).toBe("READY_FOR_PR");
  expect(result.pullRequest?.number).toBe(42);
  expect(creates).toBe(0);
});

test("provider failure is bounded and terminal repair state prevents duplicate execution", async () => {
  const { root, repo, baseline } = await setup();
  const config = { ...loadConfig(env), workspaceRoot: root, repairMaxAttempts: 1 };
  const failed = await dispatchRepair({ ...input(config, repo, baseline, { id: "repair-provider", status: "AUTHORIZED" }), executor: deterministicSubprocessExecutor("missing-provider-fixture") });
  expect(failed.status).toBe("FAILED");
  const duplicate = await dispatchRepair({ ...input(config, repo, baseline, { id: "repair-provider", status: "FAILED" }) });
  expect(duplicate.status).toBe("FAILED");
});

test("the gate and PR see the tested commit while the registered branch stays unchanged", async () => {
  const { root, repo, baseline } = await setup();
  const config = { ...loadConfig(env), workspaceRoot: root, allowAutonomousPrCreation: true };
  let candidate = "";
  const testInput = input(config, repo, baseline);
  testInput.backend.evaluateCandidate = async (_claim: unknown, _run: unknown, _id: string, data: any) => {
    candidate = data.candidate_revision;
    expect(candidate).not.toBe(baseline);
    expect(execFileSync("git", ["-C", repo, "show", candidate + ":app/invoice.py"], { encoding: "utf8" }).trim()).toBe("total = 9600");
    return { decision: "PASSED" };
  };
  const result = await dispatchRepair({ ...testInput, executor: deterministicExecutor(async workspace =>
    writeFile(join(workspace.path, "app", "invoice.py"), "total = 9600\n")),
    pullRequest: async ({ candidateRevision }) => {
      expect(candidateRevision).toBe(candidate);
      return { number: 1, url: "https://example.invalid/1" };
    } });
  expect(result.status).toBe("READY_FOR_PR");
  expect(execFileSync("git", ["-C", repo, "rev-parse", "HEAD"], { encoding: "utf8" }).trim()).toBe(baseline);
});

test("reject edits after tests before any publication", async () => {
  const { root, repo, baseline } = await setup();
  const config = { ...loadConfig(env), workspaceRoot: root, allowAutonomousPrCreation: true };
  const testInput = input(config, repo, baseline);
  let published = false;
  await expect(dispatchRepair({ ...testInput, executor: deterministicExecutor(async workspace =>
    writeFile(join(workspace.path, "app", "invoice.py"), "total = 9600\n")),
    sonar: async workspace => {
      await writeFile(join(workspace.path, "app", "invoice.py"), "total = 0\n");
      return "PASSED";
    },
    pullRequest: async () => { published = true; throw new Error("Unexpected publication"); },
  })).rejects.toThrow("Candidate changed");
  expect(published).toBe(false);
});
