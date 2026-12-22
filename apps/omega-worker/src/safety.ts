import { spawn } from "node:child_process";
import { mkdtemp, readFile, readdir, realpath, rm, stat } from "node:fs/promises";
import { tmpdir } from "node:os";
import { isAbsolute, join, relative, resolve, sep } from "node:path";
import type { WorkerConfig } from "./config.js";

const forbidden = /(^|[\\/])(\.env(?:\.[^\\/]*)?|\.git|\.ssh|id_rsa|id_ed25519|[^\\/]*\.pem|[^\\/]*\.key)([\\/]|$)/i;

export async function safePath(root: string, supplied: string) {
  if (!supplied || isAbsolute(supplied) || supplied.includes("..") || forbidden.test(supplied)) throw new Error("Path not allowed");
  const base = await realpath(root);
  const target = await realpath(resolve(base, supplied));
  assertContained(base, target);
  return target;
}

export function assertContained(base: string, target: string) {
  const rel = relative(base, target);
  if (!rel || rel.startsWith("..") || isAbsolute(rel) || forbidden.test(rel)) throw new Error("Path not allowed");
}

export async function readSource(config: WorkerConfig, path: string) {
  const normalized = path.replaceAll("\\", "/");
  if (!config.allowedSourceRoots.some(root => normalized.startsWith(`${root.replaceAll("\\", "/")}/`))) {
    throw new Error("Source is outside approved profile roots");
  }
  const target = await safePath(config.targetRepoPath, path);
  if (!/\.(py|ts|tsx|js|json|md)$/.test(target)) throw new Error("Source type not allowed");
  if ((await stat(target)).size > config.maxOutputBytes) throw new Error("Source exceeds output limit");
  return (await readFile(target, "utf8")).slice(0, config.maxOutputBytes);
}

export async function listSource(config: WorkerConfig, limit = 200) {
  const root = await realpath(config.targetRepoPath);
  const result: string[] = [];
  const ignoredDirectory = /(^|[\\/])(node_modules|dist|coverage|\.venv|data)([\\/]|$)/i;
  const walk = async (directory: string): Promise<void> => {
    if (result.length >= limit) return;
    const entries = (await readdir(directory, { withFileTypes: true })).sort((a, b) => a.name.localeCompare(b.name));
    for (const entry of entries) {
      if (result.length >= limit || forbidden.test(entry.name) || entry.isSymbolicLink()) continue;
      const full = resolve(directory, entry.name);
      const rel = relative(root, full);
      if (rel.startsWith("..") || forbidden.test(rel) || ignoredDirectory.test(rel)) continue;
      if (entry.isDirectory()) {
        await walk(full);
      } else if (entry.isFile() && /\.(py|ts|tsx|js|json|md)$/.test(rel)) {
        result.push(rel.replaceAll(sep, "/"));
      }
    }
  };
  await walk(root);
  return result;
}

export type TestResult = { selector: string; exit_code: number | null; duration_ms: number; stdout: string; stderr: string; timed_out: boolean; infrastructure_failure: boolean };

export async function runApprovedTest(config: WorkerConfig, selector: string, signal?: AbortSignal): Promise<TestResult> {
  const selectorPath = selector.split("::", 1)[0];
  if (!config.allowedTests.some(approved => selector === approved || selector.startsWith(`${approved}::`)) || !/^[a-zA-Z0-9_./:\[\]-]+$/.test(selector)) throw new Error("Test selector not approved");
  const path = selectorPath;
  await safePath(config.targetRepoPath, path);
  const temporary = await mkdtemp(join(tmpdir(), "promisegate-test-"));
  const db = join(temporary, "minierp.sqlite");
  const started = Date.now();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), config.toolTimeoutMs);
  signal?.addEventListener("abort", () => controller.abort(), { once: true });
  const env: NodeJS.ProcessEnv = {
    PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, TEMP: temporary, TMP: temporary,
    PYTHONDONTWRITEBYTECODE: "1", PYTHONPATH: config.targetRepoPath, MINIERP_DATABASE_URL: `sqlite:///${db.replaceAll("\\", "/")}`,
    APP_ENV: "test", JWT_SECRET: "synthetic-test-only-key-not-a-production-secret",
    INTERNAL_API_TOKEN: "synthetic-test-only-worker-not-production",
  };
  try {
    const command = config.runnerType === "PYTEST"
      ? { executable: config.executablePath, args: ["-m", "pytest", selector, "-q", "--maxfail=1"] }
      : config.runnerType === "VITEST"
        ? { executable: config.executablePath, args: ["exec", "vitest", "run", selector] }
        : { executable: config.executablePath, args: /(?:^|[\\/])node(?:\.exe)?$/i.test(config.executablePath) ? ["--test", selector] : ["test", "--", selector] };
    const child = spawn(command.executable, command.args, {
      cwd: config.workingDirectory, env, shell: false, signal: controller.signal, windowsHide: true,
    });
    let stdout = "", stderr = "";
    child.stdout.on("data", (chunk: Buffer) => { stdout += chunk.toString("utf8").slice(0, Math.max(0, config.maxOutputBytes - stdout.length)); });
    child.stderr.on("data", (chunk: Buffer) => { stderr += chunk.toString("utf8").slice(0, Math.max(0, config.maxOutputBytes - stderr.length)); });
    const exit_code = await new Promise<number | null>((finish, reject) => {
      child.on("error", error => controller.signal.aborted ? finish(null) : reject(error));
      child.on("close", finish);
    });
    return { selector, exit_code, duration_ms: Date.now() - started, stdout, stderr,
      timed_out: controller.signal.aborted, infrastructure_failure: exit_code === 2 || exit_code === 4 || exit_code === 5 };
  } finally {
    clearTimeout(timer);
    await rm(temporary, { recursive: true, force: true });
  }
}
