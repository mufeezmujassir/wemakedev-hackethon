import { tmpdir } from "node:os";
import { join } from "node:path";
import { mkdtemp, rm, readFile } from "node:fs/promises";
import { spawn } from "node:child_process";
import type { CandidateWorkspace } from "./workspace-manager.js";

export type SonarQualityGate = "PASSED" | "FAILED" | "PENDING" | "UNAVAILABLE" | "NOT_EXECUTED";

export async function runSonarQualityGate(scanner: string | undefined, workspace: CandidateWorkspace, sourceTreeHash: string, signal: AbortSignal): Promise<SonarQualityGate> {
  if (!scanner) return "NOT_EXECUTED";
  if (scanner.endsWith(".js")) return scanWithNode(scanner, workspace, signal);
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

export async function readGate(taskId: string, project: string, token: string,
  signal: AbortSignal, transport = fetch): Promise<SonarQualityGate> {
  const get = async (path: string) => {
    const response = await transport("https://sonarcloud.io/api/" + path, {
      signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]), redirect: "error",
      headers: { Authorization: "Bearer " + token },
    });
    if (!response.ok) throw new Error("SonarCloud request rejected");
    return response.json();
  };
  const { task } = await get("ce/task?id=" + encodeURIComponent(taskId));
  if (task?.id !== taskId || task.componentKey !== project || task.status !== "SUCCESS" || !task.analysisId) {
    return "FAILED";
  }
  const { projectStatus } = await get("qualitygates/project_status?analysisId=" + encodeURIComponent(task.analysisId));
  return projectStatus?.status === "OK" ? "PASSED" : "FAILED";
}

async function scanWithNode(scanner: string, workspace: CandidateWorkspace, signal: AbortSignal): Promise<SonarQualityGate> {
  const key = process.env.REPAIR_SONAR_PROJECT;
  const org = process.env.REPAIR_SONAR_ORGANIZATION;
  const token = process.env.REPAIR_SONAR_TOKEN;
  if (!key || !org || !token || !workspace.candidateRevision) return "UNAVAILABLE";
  const directory = await mkdtemp(join(tmpdir(), "promisegate-sonar-"));
  const report = join(directory, "report-task.txt");
  try {
    const args = [scanner, "-Dsonar.host.url=https://sonarcloud.io", "-Dsonar.organization=" + org,
      "-Dsonar.projectKey=" + key, "-Dsonar.projectBaseDir=" + workspace.path,
      // A dedicated candidate project supports free-plan scans without changing the product main project.
      "-Dsonar.scm.revision=" + workspace.candidateRevision,
      "-Dsonar.scanner.metadataFilePath=" + report, "-Dsonar.qualitygate.wait=true"];
    if (process.env.REPAIR_SONAR_CACHE) args.push("-Dsonar.userHome=" + process.env.REPAIR_SONAR_CACHE);
    if (process.env.REPAIR_DEDICATED_SONAR_PROJECT !== "true") args.push("-Dsonar.branch.name=" + workspace.branch);
    const child = spawn(process.execPath, args, { cwd: workspace.path, signal,
      shell: false, windowsHide: true, stdio: "ignore", env: {
        PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, JAVA_HOME: process.env.JAVA_HOME,
        APPDATA: process.env.APPDATA, LOCALAPPDATA: process.env.LOCALAPPDATA, HOME: process.env.HOME, USERPROFILE: process.env.USERPROFILE, TEMP: directory, TMP: directory,
        SONAR_TOKEN: token,
      } });
    const code = await new Promise<number | null>((resolve, reject) => {
      child.on("error", reject);
      child.on("close", resolve);
    });
    if (code !== 0) return "FAILED";
    const task = /^ceTaskId=([a-zA-Z0-9_-]+)\r?$/m.exec(await readFile(report, "utf8"));
    if (!task) return "UNAVAILABLE";
    return await readGate(task[1], key, token, signal);
  } catch {
    return "UNAVAILABLE";
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
}
