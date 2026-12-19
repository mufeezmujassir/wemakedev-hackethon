import { expect, test } from "vitest";
import { validateDiff } from "../src/repair/diff-validator.js";
import { deterministicSubprocessExecutor, dispatchRepair } from "../src/repair/dispatcher.js";

test("diff validation rejects path escapes, cross-project paths, and protected tests", () => {
  expect(validateDiff(["../other/app.py"], ["app"], ["tests"]).valid).toBe(false);
  expect(validateDiff(["other/app.py"], ["app"], ["tests"]).unauthorized).toEqual(["other/app.py"]);
  expect(validateDiff(["tests/test_orders.py"], ["app"], ["tests"]).protected).toEqual(["tests/test_orders.py"]);
});

test("deterministic subprocess fixture captures output and exit status", async () => {
  const executor = deterministicSubprocessExecutor(process.execPath, ["-e", "process.stdout.write('FIXTURE_OK')"]);
  const result = await executor.execute({ path: ".", baselineRevision: "baseline", branch: "fixture" }, "test", new AbortController().signal);
  expect(result.exitCode).toBe(0);
  expect(result.stdout).toBe("FIXTURE_OK");
  expect(result.promptHash).toHaveLength(64);
});

test("terminal repair state is idempotent and does not create another workspace", async () => {
  const result = await dispatchRepair({
    config: {} as any,
    backend: {} as any,
    claim: {} as any,
    run: {} as any,
    repair: { id: "repair-1", status: "COMPLETED" },
    scope: {},
    testExecutor: async () => { throw new Error("must not execute tests"); },
    sonar: async () => "NOT_EXECUTED",
    signal: new AbortController().signal,
  });
  expect(result.status).toBe("COMPLETED");
});

