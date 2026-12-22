import { BackendClient, type Claim } from "./backend.js";
import { loadConfig } from "./config.js";
import { PublicationError } from "./repair/dispatcher.js";
import { executeInvestigation, openJournal } from "./workflow.js";
import { createLogger } from "./logger.js";
import { boundedBackoffMs, ProviderResilienceError } from "./provider-resilience.js";

const config = loadConfig();
const logger = createLogger(config);

function log(eventType: string, fields: Record<string, string | number | boolean | null> = {}) {
  void logger.write(eventType, fields);
}
const backend = new BackendClient(config);
const journal = await openJournal(config);
const shutdown = new AbortController();
process.once("SIGINT", () => shutdown.abort());
process.once("SIGTERM", () => shutdown.abort());

async function sleep(ms: number) {
  if (shutdown.signal.aborted) return;
  await new Promise<void>(resolve => {
    const finish = () => { clearTimeout(timer); shutdown.signal.removeEventListener("abort", finish); resolve(); };
    const timer = setTimeout(finish, ms);
    shutdown.signal.addEventListener("abort", finish, { once: true });
  });
}


let providerCooldownUntil = 0;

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
      log("JOB_HEARTBEAT", { job_id: claim.id, ticket_id: claim.ticket_id, status: "RUNNING" });
    } catch {
      lostLease = true;
      job.abort();
      log("JOB_FAILED", { job_id: claim.id, ticket_id: claim.ticket_id, status: "LEASE_LOST", error_code: "LEASE_LOST" });
    }
  }, config.heartbeatIntervalMs);
  try {
    log("AGENT_STARTED", { job_id: claim.id, ticket_id: claim.ticket_id, stage: "CONTEXT_LOADING", status: "RUNNING" });
    const run = await executeInvestigation(config, backend, claim, journal, job.signal);
    log("AGENT_COMPLETED", { job_id: claim.id, ticket_id: claim.ticket_id, run_id: run.id, stage: run.current_stage, status: run.status });
    if (run.recovery_count && run.recovery_count > 0) {
      log("WORKER_RECOVERED", { job_id: claim.id, ticket_id: claim.ticket_id, run_id: run.id, status: "RESUMED", recovery_count: run.recovery_count });
    }
    log("JOB_COMPLETED", { job_id: claim.id, ticket_id: claim.ticket_id, run_id: run.id, status: "COMPLETED" });
  } catch (error) {
    if (error instanceof PublicationError && !lostLease && claim.attempt_count < claim.max_attempts) {
      try {
        await backend.defer(claim, "PUBLICATION_PENDING", new Date(Date.now() + 30000).toISOString());
        log("PUBLICATION_PENDING", { job_id: claim.id, status: "RETRY_PENDING" });
      } catch { log("job_deferral_rejected", { job_id: claim.id }); }
      return;
    }
    const failure = error instanceof ProviderResilienceError ? error.failure : undefined;
    const transient = failure && (["RATE_LIMITED", "NETWORK_TIMEOUT", "TEMPORARY_OUTAGE"].includes(failure.kind) ||
      (failure.kind === "INVALID_OUTPUT" && claim.attempt_count === 1));
    if (transient && !lostLease) {
      const count = Math.max(0, claim.attempt_count - 1);
      if (count < config.providerMaxDeferrals && claim.attempt_count < claim.max_attempts) {
        const delay = Math.max(failure.retryAfterMs ?? 0, boundedBackoffMs(count, config.providerCooldownMs, config.providerCooldownMs * 8));

        providerCooldownUntil = Math.max(providerCooldownUntil, Date.now() + delay);
        log(failure.kind === "RATE_LIMITED" ? "PROVIDER_RATE_LIMITED" : "PROVIDER_DEFERRED", { job_id: claim.id, ticket_id: claim.ticket_id, status: "DEFERRED", error_code: failure.kind });
        log("PROVIDER_COOLDOWN_STARTED", { job_id: claim.id, ticket_id: claim.ticket_id, status: "WAITING" });
        try { await backend.defer(claim, `PROVIDER_${failure.kind}`, new Date(Date.now() + delay).toISOString()); log("JOB_DEFERRED", { job_id: claim.id, ticket_id: claim.ticket_id, status: "RETRY_PENDING" }); }
        catch { log("job_deferral_rejected", { job_id: claim.id, ticket_id: claim.ticket_id }); }
      } else {
        try { await backend.fail(claim, "PROVIDER_DEFERRAL_LIMIT"); } catch { log("job_failure_report_rejected", { job_id: claim.id }); }
      }
    } else {
      log("JOB_FAILED", { job_id: claim.id, ticket_id: claim.ticket_id, error_code: lostLease ? "LEASE_LOST" : failure?.kind ?? "INVESTIGATION_FAILED" });
      if (!lostLease) {
        try { await backend.fail(claim, job.signal.aborted ? "DEADLINE_EXCEEDED" : failure?.kind ?? "INVESTIGATION_FAILED"); }
        catch { log("job_failure_report_rejected", { job_id: claim.id }); }
      }
    }
  } finally {
    clearInterval(heartbeat);
    clearTimeout(deadline);
    shutdown.signal.removeEventListener("abort", stop);
    job.abort();
  }
}

try {
  log("WORKER_STARTED", { status: "RUNNING" });
  while (!shutdown.signal.aborted) {
    try {
      if (Date.now() < providerCooldownUntil) { await sleep(Math.min(providerCooldownUntil - Date.now(), config.pollIntervalMs)); continue; }
      const jobs = await backend.pending(shutdown.signal);
      if (jobs.length === 0) log("WORKER_IDLE", { status: "IDLE" });
      for (const job of jobs) {
        if (shutdown.signal.aborted || Date.now() < providerCooldownUntil) break;
        if (process.env.OMEGA_JOB_ID && job.id !== process.env.OMEGA_JOB_ID) continue;
        let claim: Claim;
        try { claim = await backend.claim(job, shutdown.signal); }
        catch { continue; } // An atomic claim may legitimately lose to another worker.
        log("JOB_CLAIMED", { job_id: claim.id, ticket_id: claim.ticket_id, status: "CLAIMED" });
        await processJob(claim);
      }
    } catch {
      log("WORKER_IDLE", { status: "BACKEND_UNAVAILABLE" });
    }
    await sleep(config.pollIntervalMs);
  }
} finally {
  journal.close();
  log("WORKER_STOPPED", { status: "STOPPED" });
  await logger.close();
}
