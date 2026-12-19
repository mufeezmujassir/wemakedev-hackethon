import { execFileSync } from "node:child_process";
import { mkdtemp, mkdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, expect, test } from "vitest";
import { loadConfig } from "../src/config.js";
import { deterministicExecutor, dispatchRepair } from "../src/repair/dispatcher.js";

const cleanup: string[] = [];
const env = { BACKEND_BASE_URL: "http://127.0.0.1:1", INTERNAL_API_TOKEN: "x".repeat(40), OMEGA_MODEL: "groq:test", OMEGA_MODEL_API_KEY: "test-key", OMEGA_ALLOWED_TESTS: "tests" };

afterEach(async () => { while (cleanup.length) await rm(cleanup.pop()!, { recursive: true, force: true }); });

test("deterministic dispatcher completes an isolated candidate without enabling PR creation", async () => {
  const root = await mkdtemp(join(tmpdir(), "promisegate-dispatch-"));
  cleanup.push(root);
  const repo = join(root, "repo");
  await mkdir(join(repo, "app"), { recursive: true });
  await mkdir(join(repo, "tests"), { recursive: true });
  await writeFile(join(repo, "app", "orders.py"), "value = 1\n");
  await writeFile(join(repo, "tests", "test_orders.py"), "def test_orders(): pass\n");
  execFileSync("git", ["init", "-q", repo]);
  execFileSync("git", ["-C", repo, "config", "user.email", "test@example.invalid"]);
  execFileSync("git", ["-C", repo, "config", "user.name", "PromiseGate Test"]);
  execFileSync("git", ["-C", repo, "add", "."]);
  execFileSync("git", ["-C", repo, "commit", "-qm", "baseline"]);
  const baseline = execFileSync("git", ["-C", repo, "rev-parse", "HEAD"], { encoding: "utf8" }).trim();
  const config = { ...loadConfig(env), targetRepoPath: repo, workspaceRoot: root, protectedPaths: ["tests", ".env"], allowedSourceRoots: ["app"] };
  const backend = { evaluateCandidate: async () => ({ id: "post-gate", decision: "PASSED" }) } as any;
  const result = await dispatchRepair({
    config, backend, claim: { id: "job", ticket_id: "ticket", status: "CLAIMED", attempt_count: 1, max_attempts: 2, lease_token: "lease", lease_expires_at: "future", worker_id: "worker" } as any,
    run: { id: "run", job_id: "job", run_number: 1, status: "COMPLETED", current_stage: "FINISHED", project_id: "project", source_revision: baseline, source_tree_hash: "a".repeat(64), input_snapshot: {} },
    repair: { id: "repair", status: "AUTHORIZED" },
    scope: { source_paths: ["app/orders.py"], proposed_strategy: "restore value", expected_behavior: "2", observed_behavior: "1", target_test_selector: "tests/test_orders.py", protected_test_selectors: [], pre_repair_gate_id: "pre-gate" },
    executor: deterministicExecutor(async workspace => { await writeFile(join(workspace.path, "app", "orders.py"), "value = 2\n"); }),
    testExecutor: async (_workspace, selector) => ({ selector, exit_code: 0, stdout: "pass", stderr: "", timed_out: false, infrastructure_failure: false, duration_ms: 1 }),
    sonar: async () => "PASSED",
    signal: new AbortController().signal,
  });
  expect(result.status).toBe("COMPLETED");
  expect(result.diff.modified).toEqual(["app/orders.py"]);
  expect(result.target).toMatchObject({ exit_code: 0 });
  expect(result.sonar).toBe("PASSED");
  expect(result.pullRequest).toBeUndefined();
});
