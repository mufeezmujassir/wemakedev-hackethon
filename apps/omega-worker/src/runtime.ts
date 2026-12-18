import { realpath } from "node:fs/promises";
import { isAbsolute, relative, resolve } from "node:path";
import type { WorkerConfig } from "./config.js";
import { listSource } from "./safety.js";

type ProjectContext = {
  project?: { id: string; execution_policy: string } | null;
  repository?: { id: string; provider: string; workspace_reference: string; status: string } | null;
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
  if (context.repository.provider !== "LOCAL_WORKSPACE") throw new Error("This worker currently supports registered local workspaces only");
  const target = resolve(config.workspaceRoot, context.repository.workspace_reference);
  const targetReal = await realpath(target);
  const rootReal = await realpath(config.workspaceRoot);
  contained(rootReal, targetReal);
  const workingDirectory = resolve(config.projectRoot, context.execution_profile.working_directory);
  const executableReference = context.execution_profile.executable_reference;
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
    /\.(py|js|ts|tsx)$/.test(file),
  );
  if (runtime.allowedTests.length === 0) throw new Error("No approved tests found in the execution profile roots");
  return runtime;
}
