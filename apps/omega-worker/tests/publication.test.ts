import { expect, test, vi } from "vitest";
import { githubPublisher } from "../src/repair/github.js";
import { readGate } from "../src/repair/sonar.js";

const options = { repo: "example/billing", base: "main", baseline: "a".repeat(40), checkout: ".", token: "fixture" };
const request = { branch: "codex/repair-11111111-1111-4111-8111-111111111111", title: "Repair",
  body: "Evidence", candidateRevision: "b".repeat(40) };
const signal = new AbortController().signal;

test("publish the exact candidate as a draft and reuse the existing open PR", async () => {
  const pr = { number: 3, state: "open", base: { ref: "main", sha: options.baseline },
    head: { sha: request.candidateRevision, ref: request.branch, repo: { full_name: options.repo } } };
  let published = false;
  let created = 0;
  const push = vi.fn(async () => { published = true; });
  const transport = async (url: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    if (path.endsWith("/branches/main")) return Response.json({ commit: { sha: options.baseline } });
    if (path.includes("/branches/")) return published ? Response.json({ commit: pr.head }) : new Response(null, { status: 404 });
    expect(path).toBe("/repos/example/billing/pulls");
    if (init?.method === "GET") return Response.json(created ? [pr] : []);
    expect(JSON.parse(String(init?.body))).toMatchObject({ draft: true, base: "main", head: request.branch });
    created++;
    return Response.json(pr);
  };
  const publish = githubPublisher(options, transport, push);
  for (let i = 0; i < 2; i++) expect((await publish(request, signal)).number).toBe(3);
  expect(created).toBe(1);
  expect(push).toHaveBeenCalledExactlyOnceWith(request.candidateRevision, request.branch, signal);
});

test("a moved base or a conflicting branch cannot be published", async () => {
  const push = vi.fn();
  for (const changedBase of [true, false]) {
    const transport = async (url: string | URL | Request) => Response.json({
      commit: { sha: changedBase || !String(url).endsWith("/main") ? "c".repeat(40) : options.baseline },
    });
    await expect(githubPublisher(options, transport, push)(request, signal)).rejects.toThrow(/advanced|conflict/);
  }
  expect(push).not.toHaveBeenCalled();
});

test("Sonar gate must belong to the submitted analysis and project", async () => {
  for (const [key, status, expected] of [["billing", "OK", "PASSED"], ["other", "OK", "FAILED"], ["billing", "ERROR", "FAILED"]]) {
    const transport = async (url: string | URL | Request) => {
      if (String(url).endsWith("ce/task?id=task")) return Response.json({
        task: { id: "task", componentKey: key, status: "SUCCESS", analysisId: "analysis" },
      });
      expect(String(url)).toMatch(/project_status\?analysisId=analysis$/);
      return Response.json({ projectStatus: { status } });
    };
    expect(await readGate("task", "billing", "fixture", signal, transport)).toBe(expected);
  }
});
