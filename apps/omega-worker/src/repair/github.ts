import { execFile } from "node:child_process";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { promisify } from "node:util";
import { gitExecutable } from "../git.js";
import type { PullRequestAdapter } from "./dispatcher.js";

type Publication = {
  repo: string; base: string; baseline: string; checkout: string; token: string;
};
type Push = (revision: string, branch: string, signal: AbortSignal) => Promise<void>;

async function pushCandidate(options: Publication, revision: string, branch: string, signal: AbortSignal) {
  // Do not give repository hooks, local Git settings or the agent access to credentials.
  const cwd = await mkdtemp(join(tmpdir(), "promisegate-publish-"));
  const git = (args: string[], extra: NodeJS.ProcessEnv = {}) =>
    promisify(execFile)(gitExecutable, args, { cwd, signal, timeout: 60000, windowsHide: true,
      env: { SystemRoot: process.env.SystemRoot, GIT_TERMINAL_PROMPT: "0", GIT_CONFIG_NOSYSTEM: "1",
        GIT_CONFIG_GLOBAL: process.platform === "win32" ? "NUL" : "/dev/null", ...extra } });
  try {
    await git(["init", "--bare", "--quiet"]);
    await git(["fetch", "--no-tags", "--quiet", "--", options.checkout, revision]);
    const parents = await git(["show", "-s", "--format=%P", revision]);
    if (parents.stdout.trim() !== options.baseline) throw new Error("Unexpected repair parent");
    const ref = "refs/heads/" + branch;
    const auth = Buffer.from("x-access-token:" + options.token).toString("base64");
    await git(["-c", "http.followRedirects=false", "push", "--force-with-lease=" + ref + ":",
      "https://github.com/" + options.repo + ".git", revision + ":" + ref], {
      GIT_CONFIG_COUNT: "1", GIT_CONFIG_KEY_0: "http.https://github.com/.extraHeader",
      GIT_CONFIG_VALUE_0: "Authorization: Basic " + auth,
    });
  } finally {
    await rm(cwd, { recursive: true, force: true });
  }
}

export function githubPublisher(options: Publication, transport = fetch,
  push: Push = (revision, branch, signal) => pushCandidate(options, revision, branch, signal)): PullRequestAdapter {
  const { repo, base, baseline, token } = options;
  if (!/^[a-z0-9-]+\/[a-z0-9_][a-z0-9._-]*$/i.test(repo) || !base || !token ||
      !/^[a-f0-9]{40}$/.test(baseline)) throw new Error("Missing GitHub publication identity");
  const owner = repo.split("/")[0];
  return async ({ branch, candidateRevision, title, body }, signal) => {
    if (!/^codex\/repair-[a-f0-9-]{36}$/.test(branch) || branch === base ||
        !/^[a-f0-9]{40}$/.test(candidateRevision) || candidateRevision === baseline) {
      throw new Error("Invalid candidate revision or branch");
    }
    const request = async (path: string, data?: object, optional = false) => {
      const response = await transport("https://api.github.com/repos/" + repo + path, {
        signal: AbortSignal.any([signal, AbortSignal.timeout(20000)]), redirect: "error",
        headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
        method: data ? "POST" : "GET", body: data ? JSON.stringify(data) : undefined,
      });
      if (optional && response.status === 404) return undefined;
      if (!response.ok) throw new Error("GitHub publication failed: " + response.status);
      return response.json();
    };
    const readBranch = (name: string, optional = false) =>
      request("/branches/" + encodeURIComponent(name), undefined, optional);
    const checkBase = async () => {
      if ((await readBranch(base)).commit.sha !== baseline) throw new Error("GitHub base advanced");
    };
    await checkBase();
    const existing = await readBranch(branch, true);
    if (existing && existing.commit.sha !== candidateRevision) throw new Error("Repair branch conflict");
    const query = new URLSearchParams({ state: "all", head: owner + ":" + branch });
    const matches = await request("/pulls?" + query);
    if (!Array.isArray(matches) || matches.length > 1 || (matches.length && !existing)) {
      throw new Error("Ambiguous repair PR history");
    }
    if (!existing) {
      await push(candidateRevision, branch, signal);
      if ((await readBranch(branch)).commit.sha !== candidateRevision) throw new Error("Remote commit mismatch");
    }
    await checkBase();
    const pr = matches[0] ?? await request("/pulls", { title, body, base, head: branch, draft: true });
    if (pr.state !== "open" || pr.head.sha !== candidateRevision || pr.head.ref !== branch ||
        pr.head.repo.full_name.toLowerCase() !== repo.toLowerCase() || pr.base.ref !== base ||
        pr.base.sha !== baseline || !Number.isSafeInteger(pr.number) || pr.number < 1) {
      throw new Error("Unexpected GitHub PR identity");
    }
    return { number: pr.number, url: "https://github.com/" + repo + "/pull/" + pr.number };
  };
}
