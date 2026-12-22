import { readFile } from "node:fs/promises";
import { spawn } from "node:child_process";
import type { CandidateWorkspace } from "./workspace-manager.js";

export type SonarQualityGate = "PASSED" | "FAILED" | "PENDING" | "UNAVAILABLE" | "NOT_EXECUTED";

export async function runSonarQualityGate(scanner: string | undefined, workspace: CandidateWorkspace, sourceTreeHash: string, signal: AbortSignal): Promise<SonarQualityGate> {
  if (!scanner) return "NOT_EXECUTED";
  const child = spawn(scanner, ["-Dsonar.qualitygate.wait=true", `-Dsonar.projectBaseDir=${workspace.path}`, `-Dpromisegate.sourceTreeHash=${sourceTreeHash}`], { cwd: workspace.path, shell: false, windowsHide: true, env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, SONAR_TOKEN: process.env.SONAR_TOKEN }, signal });
  let output = "";
  child.stdout.on("data", (chunk: Buffer) => { output += chunk.toString("utf8").slice(0, 65536); });
  child.stderr.on("data", (chunk: Buffer) => { output += chunk.toString("utf8").slice(0, 65536); });
  const code = await new Promise<number>((resolve) => { child.on("error", () => resolve(-1)); child.on("close", value => resolve(value ?? -1)); });
  if (code < 0) return "UNAVAILABLE";
  if (code !== 0) return "FAILED";
  try {
    const report = JSON.parse(await readFile(`${workspace.path}/.sonarqube/quality-gate.json`, "utf8")) as { taskId?: string; candidateSourceTreeHash?: string; qualityGateStatus?: string };
    if (!report.taskId || report.candidateSourceTreeHash !== sourceTreeHash) return "PENDING";
    if (report.qualityGateStatus === "PASSED") return "PASSED";
    if (report.qualityGateStatus === "FAILED") return "FAILED";
    return "PENDING";
  } catch {
    return "PENDING";
  }
}
