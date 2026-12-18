import { BackendClient } from "../src/backend.js";
import { loadConfig } from "../src/config.js";
import { executeInvestigation, openJournal } from "../src/workflow.js";

const config = loadConfig();
const targets = (process.env.PHASE03C_JOB_IDS ?? "").split(",").filter(Boolean);
if (targets.length === 0 || targets.some(id => !/^[a-f0-9-]{36}$/i.test(id))) {
  throw new Error("Explicit synthetic verification job IDs required");
}
const backend = new BackendClient(config);
const journal = await openJournal(config);
try {
  for (const id of targets) {
    const job = (await backend.pending()).find(item => item.id === id);
    if (!job) {
      console.log(JSON.stringify({ job_id: id, status: "NOT_ELIGIBLE" }));
      continue;
    }
    const claim = await backend.claim(job);
    console.log(JSON.stringify({ job_id: id, status: "CLAIMED" }));
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), config.jobTimeoutMs);
    try {
      const run = await executeInvestigation(config, backend, claim, journal, controller.signal);
      console.log(JSON.stringify({ job_id: id, run_id: run.id, status: run.status,
        stage: run.current_stage, recovery_count: run.recovery_count }));
    } catch (error) {
      console.log(JSON.stringify({ job_id: id, status: "INTERRUPTED_OR_FAILED",
        reason: error instanceof Error ? error.message : "Unknown error" }));
      try { await backend.fail(claim, controller.signal.aborted ? "DEADLINE_EXCEEDED" : "INVESTIGATION_FAILED"); }
      catch { /* The lease may have expired; backend fencing remains authoritative. */ }
    } finally {
      clearTimeout(timeout);
    }
  }
} finally {
  journal.close();
}
