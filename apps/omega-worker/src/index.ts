import { BackendClient, type Claim } from "./backend.js";
import { loadConfig } from "./config.js";
import { executeInvestigation, openJournal } from "./workflow.js";

function log(event_type: string, fields: Record<string, string | number | boolean | null> = {}) {
  console.log(JSON.stringify({ timestamp: new Date().toISOString(), log_level: "INFO", event_type, ...fields }));
}

const config = loadConfig();
const backend = new BackendClient(config);
const journal = await openJournal(config);
const shutdown = new AbortController();
process.once("SIGINT", () => shutdown.abort());
process.once("SIGTERM", () => shutdown.abort());

async function sleep(ms: number) {
  if (shutdown.signal.aborted) return;
  await new Promise<void>(resolve => {
    const timer = setTimeout(resolve, ms);
    shutdown.signal.addEventListener("abort", () => { clearTimeout(timer); resolve(); }, { once: true });
  });
}

async function processJob(claim: Claim) {
  const job = new AbortController();
  const stop = () => job.abort();
  shutdown.signal.addEventListener("abort", stop, { once: true });
  const deadline = setTimeout(stop, config.jobTimeoutMs);
  let lostLease = false;
  const heartbeat = setInterval(async () => {
    if (job.signal.aborted) return;
    try {
      await backend.heartbeat(claim, job.signal);
    } catch {
      lostLease = true;
      job.abort();
      log("lease_lost", { job_id: claim.id, worker_id: config.workerId });
    }
  }, config.heartbeatIntervalMs);
  try {
    log("job_started", { job_id: claim.id, ticket_id: claim.ticket_id, worker_id: config.workerId });
    await executeInvestigation(config, backend, claim, journal, job.signal);
    log("job_finished", { job_id: claim.id });
  } catch {
    log("job_failed", { job_id: claim.id, error_code: lostLease ? "LEASE_LOST" : "INVESTIGATION_FAILED" });
    if (!lostLease) {
      try { await backend.fail(claim, job.signal.aborted ? "DEADLINE_EXCEEDED" : "INVESTIGATION_FAILED"); }
      catch { log("job_failure_report_rejected", { job_id: claim.id }); }
    }
  } finally {
    clearInterval(heartbeat);
    clearTimeout(deadline);
    shutdown.signal.removeEventListener("abort", stop);
    job.abort();
  }
}

try {
  log("worker_started", { worker_id: config.workerId });
  while (!shutdown.signal.aborted) {
    try {
      for (const job of await backend.pending(shutdown.signal)) {
        if (shutdown.signal.aborted) break;
        let claim: Claim;
        try { claim = await backend.claim(job, shutdown.signal); }
        catch { continue; } // An atomic claim may legitimately lose to another worker.
        await processJob(claim);
      }
    } catch {
      log("poll_failed", { worker_id: config.workerId });
    }
    await sleep(config.pollIntervalMs);
  }
} finally {
  journal.close();
  log("worker_stopped", { worker_id: config.workerId });
}
