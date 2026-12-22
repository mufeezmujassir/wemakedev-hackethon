import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtemp, rm } from "node:fs/promises";
import { join } from "node:path";
import { tmpdir } from "node:os";
import type { WorkerConfig } from "../config.js";

export type TirionResult = { exitCode: number | null; stdout: string; stderr: string; durationMs: number; promptHash: string };

export async function runTirion(config: WorkerConfig, workspace: string, prompt: string, signal: AbortSignal): Promise<TirionResult> {
  if (!config.tirionExecutable) throw new Error("Tirion executable is not configured");
  const promptHash = createHash("sha256").update(prompt).digest("hex");
  const started = Date.now();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), config.repairTimeoutMs);
  signal.addEventListener("abort", () => controller.abort(), { once: true });
  const privateTemp = await mkdtemp(join(tmpdir(), "promisegate-tirion-"));
  const args = ["--no-subagents", "--no-memory-auto-save", "--shell-sandbox", "required", "--effort", "low", "--prompt", "-", "--format", "jsonl", "--access", "workspace", "--max-model-requests", "12", "--prompt-permission-mode", "fail-on-ask", "--timeout", String(Math.ceil(config.repairTimeoutMs / 1000)), "--ephemeral"];
  if (process.env.TIRION_BUILD_PROVIDER_PROFILE && process.env.TIRION_BUILD_BASE_MODEL) {
    args.push("--build-provider-profile", process.env.TIRION_BUILD_PROVIDER_PROFILE,
      "--build-base-model", process.env.TIRION_BUILD_BASE_MODEL);
  }
  try {
    const child = spawn(config.tirionExecutable, args, { cwd: workspace, shell: false, windowsHide: true, env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, USERPROFILE: process.env.USERPROFILE, HOME: process.env.HOME, LOCALAPPDATA: process.env.LOCALAPPDATA, APPDATA: process.env.APPDATA, TEMP: privateTemp, TMP: privateTemp }, signal: controller.signal });
    child.stdin.on("error", () => controller.abort());
    child.stdin.end(prompt);
    let stdout = "", stderr = "";
    child.stdout.on("data", (chunk: Buffer) => { stdout += chunk.toString("utf8").slice(0, Math.max(0, config.maxRepairOutputBytes - stdout.length)); });
    child.stderr.on("data", (chunk: Buffer) => { stderr += chunk.toString("utf8").slice(0, Math.max(0, config.maxRepairOutputBytes - stderr.length)); });
    const exitCode = await new Promise<number | null>((resolve, reject) => { child.on("error", error => controller.signal.aborted ? resolve(null) : reject(error)); child.on("close", resolve); });
    return { exitCode, stdout, stderr, durationMs: Date.now() - started, promptHash };
  } finally {
    clearTimeout(timer);
    await rm(privateTemp, { recursive: true, force: true });
  }
}
