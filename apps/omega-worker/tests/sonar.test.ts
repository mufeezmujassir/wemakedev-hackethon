import { expect, test } from "vitest";
import { runSonarQualityGate } from "../src/repair/sonar.js";

test("SonarQube remains fail-closed when no scanner is configured", async () => {
  const result = await runSonarQualityGate(undefined, { path: ".", baselineRevision: "baseline", branch: "repair" }, "a".repeat(64), new AbortController().signal);
  expect(result).toBe("NOT_EXECUTED");
});

test("SonarQube reports unavailable when the configured scanner cannot start", async () => {
  const result = await runSonarQualityGate("missing-sonar-scanner-command", { path: ".", baselineRevision: "baseline", branch: "repair" }, "b".repeat(64), new AbortController().signal);
  expect(result).toBe("UNAVAILABLE");
});
