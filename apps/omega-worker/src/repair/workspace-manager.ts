import { gitExecutable } from "../git.js";
import { access, mkdir, realpath } from "node:fs/promises";
import { isAbsolute, relative, resolve } from "node:path";
import { spawn } from "node:child_process";
import type { WorkerConfig } from "../config.js";

export type CandidateWorkspace = { path: string; baselineRevision: string; branch: string };

function contained(root: string, target: string) {
  const rel = relative(root, target);
  if (!rel || rel.startsWith("..") || isAbsolute(rel)) throw new Error("Candidate workspace escapes repair root");
}

async function git(root: string, args: string[]): Promise<string> {
  const child = spawn(gitExecutable, ["-C", root, ...args], { shell: false, windowsHide: true, env: { SystemRoot: process.env.SystemRoot } });
  let stdout = "", stderr = "";
  child.stdout.on("data", (chunk: Buffer) => { stdout += chunk.toString().slice(0, 4000); });
  child.stderr.on("data", (chunk: Buffer) => { stderr += chunk.toString().slice(0, 4000); });
  const code = await new Promise<number>((done, reject) => { child.on("error", reject); child.on("close", value => done(value ?? 1)); });
  if (code !== 0) throw new Error(`git ${args[0]} failed: ${stderr.slice(0, 500)}`);
  return stdout.trim();
}

export async function createCandidateWorkspace(config: WorkerConfig, baselineRevision: string, branch: string): Promise<CandidateWorkspace> {
  if (!/^[a-f0-9]{40,64}$/.test(baselineRevision) || !/^[a-z0-9._/-]{1,120}$/.test(branch) || branch.includes("..")) throw new Error("Invalid repair baseline or branch");
  const root = resolve(config.workspaceRoot, "workspaces", "repairs");
  await mkdir(root, { recursive: true });
  const rootReal = await realpath(root);
  const path = resolve(rootReal, branch.replaceAll("/", "--"));
  contained(rootReal, path);
  try { await access(path); throw new Error("Repair workspace already exists"); } catch (error) { if ((error as NodeJS.ErrnoException).code !== "ENOENT") throw error; }
  await git(config.targetRepoPath, ["diff", "--quiet", baselineRevision, "--"]);
  await git(config.targetRepoPath, ["worktree", "add", "--detach", path, baselineRevision]);
  return { path, baselineRevision, branch };
}

export async function removeCandidateWorkspace(config: WorkerConfig, workspace: CandidateWorkspace) {
  const root = await realpath(resolve(config.workspaceRoot, "workspaces", "repairs"));
  const target = await realpath(workspace.path);
  contained(root, target);
  await git(config.targetRepoPath, ["worktree", "remove", "--force", target]);
}
