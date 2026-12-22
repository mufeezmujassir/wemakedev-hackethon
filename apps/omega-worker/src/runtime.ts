import { gitExecutable } from "./git.js";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { realpath } from "node:fs/promises";
import { isAbsolute, relative, resolve } from "node:path";
import type { WorkerConfig } from "./config.js";
import { listSource } from "./safety.js";

type ProjectContext = {
  project?: { id: string; execution_policy: string } | null;
  repository?: { id: string; provider: string; repository_url?: string; default_branch?: string; workspace_reference: string; status: string } | null;
  execution_profile?: {
    id: string;
    profile_version: number;
    runner_type: "PYTEST" | "NPM_TEST" | "VITEST";
    executable_reference: string;
    working_directory: string;
    approved_test_roots: string[];
    allowed_source_roots: string[];
    protected_paths: string[];
    timeout_seconds: number;
    output_limit_bytes: number;
    status: string;
  } | null;
};

function contained(root: string, target: string) {
  const rel = relative(root, target);
  if (!rel || rel.startsWith("..") || isAbsolute(rel)) throw new Error("Registered workspace escapes managed root");
}

export async function resolveProjectRuntime(config: WorkerConfig, context: ProjectContext): Promise<WorkerConfig> {
  if (!context.project || !context.repository || !context.execution_profile) {
    throw new Error("Trusted organization, project, repository, and execution profile context is required");
  }
  if (context.project.execution_policy !== "BUG_FIX_ONLY") throw new Error("Unsupported autonomous execution policy");
  if (context.repository.status !== "ACTIVE" || context.execution_profile.status !== "ACTIVE") throw new Error("Repository execution profile is not active");
  if (!["LOCAL_WORKSPACE", "GITHUB"].includes(context.repository.provider)) throw new Error("Unsupported repository provider");
  const target = resolve(config.workspaceRoot, context.repository.workspace_reference);
  const targetReal = await realpath(target);
  const rootReal = await realpath(config.workspaceRoot);
  contained(rootReal, targetReal);
  if (context.repository.provider === "GITHUB") {
    const git = async (...args: string[]) => (await promisify(execFile)(gitExecutable, ["-C", targetReal, ...args], {
      windowsHide: true, timeout: 10000, maxBuffer: 65536,
      env: { SystemRoot: process.env.SystemRoot },
    })).stdout.trim();
    const url = context.repository.repository_url ?? "";
    const canonical = (s: string) => s.replace(/^git@github[.]com:/, "https://github.com/").replace(/[.]git$/, "").toLowerCase();
    if (!/^https:\/\/github[.]com\/[a-z0-9-]+\/[a-z0-9_][a-z0-9._-]*$/i.test(url) ||
        relative(targetReal, await realpath(await git("rev-parse", "--show-toplevel"))) ||
        canonical(await git("remote", "get-url", "origin")) !== canonical(url) ||
        await git("branch", "--show-current") !== context.repository.default_branch ||
        await git("status", "--porcelain")) throw new Error("GitHub checkout does not match clean registered origin and branch");
  }
  const workingDirectory = resolve(config.projectRoot, context.execution_profile.working_directory);
  if (relative(targetReal, await realpath(workingDirectory)) !== "") throw new Error("Working directory does not match registered project");
  const executableReference = context.execution_profile.executable_reference;
  if (context.repository.provider === "GITHUB" &&
      !((context.execution_profile.runner_type === "PYTEST" && executableReference === ".venv/Scripts/python.exe") ||
        (context.execution_profile.runner_type === "NPM_TEST" && executableReference === "node"))) {
    throw new Error("GitHub project requires a managed Python or Node executable");
  }
  const executablePath = /^[A-Za-z0-9_.-]+$/.test(executableReference)
    ? executableReference
    : resolve(config.projectRoot, executableReference);
  contained(rootReal, targetReal);
  const runtime = {
    ...config,
    targetRepoPath: targetReal,
    workingDirectory,
    executablePath,
    runnerType: context.execution_profile.runner_type,
    approvedTestRoots: context.execution_profile.approved_test_roots,
    allowedSourceRoots: context.execution_profile.allowed_source_roots,
    protectedPaths: context.execution_profile.protected_paths,
    toolTimeoutMs: context.execution_profile.timeout_seconds * 1000,
    maxOutputBytes: context.execution_profile.output_limit_bytes,
  };
  const sourceFiles = await listSource(runtime, Number.MAX_SAFE_INTEGER);
  runtime.allowedTests = sourceFiles.filter(file =>
    context.execution_profile!.approved_test_roots.some(root => file === root || file.startsWith(`${root.replaceAll("\\", "/")}/`)) &&
    /(?:^|\/)(?:test_[^/]+\.py|[^/]+_test\.py|[^/]+\.(?:test|spec)\.[jt]sx?)$/.test(file),
  );
  if (runtime.allowedTests.length === 0) throw new Error("No approved tests found in the execution profile roots");
  return runtime;
}
