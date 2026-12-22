import { z } from "zod";
import type { WorkerConfig } from "./config.js";

const id = z.uuid();
const jobSchema = z.object({ id, ticket_id: id, status: z.string(), attempt_count: z.number(), max_attempts: z.number() });
const claimSchema = jobSchema.extend({ lease_token: id, lease_expires_at: z.string(), worker_id: z.string() });
const envelope = z.object({ success: z.literal(true), data: z.unknown() });

export type Job = z.infer<typeof jobSchema>;
export type Claim = z.infer<typeof claimSchema>;
export type Run = { id: string; job_id: string; run_number: number; status: string; current_stage: string; project_id?: string | null; source_revision?: string | null; source_tree_hash?: string | null; recovery_count?: number; result?: Record<string, unknown>; input_snapshot?: unknown };
export type Evidence = { id: string; source_reference?: string | null; evidence_key: string; evidence_type: string; exit_code?: number | null; source_revision?: string | null; actual_result?: Record<string, unknown> | null };

export class BackendClient {
  constructor(private readonly config: WorkerConfig, private readonly transport: typeof fetch = fetch) {}

  private async request(path: string, method = "GET", body?: object, signal?: AbortSignal, claim?: Claim): Promise<unknown> {
    const headers: Record<string, string> = { "X-Internal-Token": this.config.internalToken, "Content-Type": "application/json" };
    if (claim) {
      headers["X-Worker-ID"] = this.config.workerId;
      headers["X-Lease-Token"] = claim.lease_token;
    }
    const response = await this.transport(`${this.config.backendBaseUrl}/api/v1${path}`, {
      method, headers,
      body: body ? JSON.stringify(body) : undefined, signal: signal ?? AbortSignal.timeout(15000),
    });
    if (!response.ok) throw new Error(`Backend request ${method} ${path} failed: HTTP ${response.status}`);
    return envelope.parse(await response.json()).data;
  }

  pending(signal?: AbortSignal): Promise<Job[]> {
    const query = new URLSearchParams();
    if (process.env.OMEGA_SUBMITTED_ONLY === "true") query.set("submitted_only", "true");
    if (process.env.OMEGA_PROJECT_ID) query.set("project_id", id.parse(process.env.OMEGA_PROJECT_ID));
    if (process.env.OMEGA_JOB_ID) query.set("job_id", id.parse(process.env.OMEGA_JOB_ID));
    const path = "/internal/jobs/pending" + (query.size ? "?" + query.toString() : "");
    return this.request(path, "GET", undefined, signal).then(data =>
      z.object({ data: z.array(jobSchema) }).parse({ data }).data);
  }
  claim(job: Job, signal?: AbortSignal): Promise<Claim> {
    return this.request(`/internal/jobs/${job.id}/claim`, "POST", { worker_id: this.config.workerId }, signal).then(data => claimSchema.parse(data));
  }
  heartbeat(claim: Claim, signal?: AbortSignal) {
    return this.request(`/internal/jobs/${claim.id}/heartbeat`, "POST", { lease_token: claim.lease_token }, signal);
  }
  progress(claim: Claim, percentage: number, currentStep: string, checkpoint?: string) {
    return this.request(`/internal/jobs/${claim.id}/progress`, "POST", {
      lease_token: claim.lease_token, progress_percentage: percentage, current_step: currentStep,
      checkpoint_reference: checkpoint,
    });
  }
  complete(claim: Claim, result: object, checkpoint?: string) {
    return this.request(`/internal/jobs/${claim.id}/complete`, "POST", {
      lease_token: claim.lease_token, result_payload: result, checkpoint_reference: checkpoint,
    });
  }
  fail(claim: Claim, code: string) {
    return this.request(`/internal/jobs/${claim.id}/fail`, "POST", {
      lease_token: claim.lease_token, error_code: code, error_message: "Investigation stopped; inspect run status" });
  }
  defer(claim: Claim, code: string, scheduledAt: string) {
    return this.request(`/internal/jobs/${claim.id}/defer`, "POST", {
      lease_token: claim.lease_token, error_code: code, error_message: code === "PUBLICATION_PENDING" ? "Draft publication pending confirmation" : "Provider capacity temporarily unavailable", scheduled_at: scheduledAt });
  }
  context(claim: Claim): Promise<any> {
    return this.request(`/internal/jobs/${claim.id}/context`, "GET", undefined, undefined, claim) as Promise<any>;
  }
  createRun(claim: Claim, sourceRevision: string | undefined, sourceTreeHash: string | undefined, provider: string, model: string): Promise<Run> {
    return this.request(`/internal/jobs/${claim.id}/runs`, "POST", {
      lease_token: claim.lease_token, worker_id: this.config.workerId,
      source_revision: sourceRevision, source_tree_hash: sourceTreeHash, provider_name: provider, model_name: model,
    }) as Promise<Run>;
  }
  latestRun(claim: Claim): Promise<Run> {
    return this.request(`/internal/jobs/${claim.id}/runs/latest`, "GET", undefined, undefined, claim) as Promise<Run>;
  }
  patchRun(claim: Claim, run: Run, patch: object): Promise<Run> {
    return this.request(`/internal/runs/${run.id}`, "PATCH", {
      worker_id: this.config.workerId, lease_token: claim.lease_token, ...patch,
    }) as Promise<Run>;
  }
  createStep(claim: Claim, run: Run, fields: object): Promise<any> {
    return this.request(`/internal/runs/${run.id}/steps`, "POST", {
      worker_id: this.config.workerId, lease_token: claim.lease_token, ...fields,
    });
  }
  patchStep(claim: Claim, stepId: string, fields: object): Promise<any> {
    return this.request(`/internal/steps/${stepId}`, "PATCH", {
      worker_id: this.config.workerId, lease_token: claim.lease_token, ...fields,
    });
  }
  evidence(claim: Claim, run: Run, fields: object): Promise<Evidence> {
    return this.request(`/internal/runs/${run.id}/evidence`, "POST", {
      worker_id: this.config.workerId, lease_token: claim.lease_token, ...fields,
    }) as Promise<Evidence>;
  }
  authorizeRepair(claim: Claim, run: Run, repairScope: object) {
    return this.request(`/internal/investigations/${run.id}/authorize-repair`, "POST", { repair_scope: repairScope }, undefined, claim) as Promise<{ decision: string; id: string; blocking_reasons: string[] }>;
  }
  createRepair(claim: Claim, run: Run, gateId: string, repairScope: object) {
    return this.request(`/internal/investigations/${run.id}/repairs`, "POST", { pre_repair_gate_id: gateId, repair_scope: repairScope }, undefined, claim) as Promise<{ id: string; status: string }>;
  }
  resumableRepairs(claim: Claim): Promise<Array<{ id: string; status: string; baseline_revision: string; candidate_revision?: string; pre_repair_gate_id: string; repair_scope: unknown }>> {
    return this.request("/internal/repairs/resumable", "GET", undefined, undefined, claim) as Promise<Array<{ id: string; status: string; baseline_revision: string; candidate_revision?: string; pre_repair_gate_id: string; repair_scope: unknown }>>;
  }
  recordPullRequest(claim: Claim, repairId: string, result: { branch: string; candidate_revision: string; number: number; url: string }) {
    return this.request(`/internal/repairs/${repairId}/pull-request`, "POST", result, undefined, claim);
  }
  recordRepairAttempt(claim: Claim, repairId: string, attempt: object) {
    return this.request(`/internal/repairs/${repairId}/attempts`, "POST", { worker_id: this.config.workerId, lease_token: claim.lease_token, ...attempt }, undefined, claim);
  }
  evaluateCandidate(claim: Claim, run: Run, repairId: string, candidate: object) {
    return this.request(`/internal/repairs/${repairId}/candidate`, "POST", candidate, undefined, claim) as Promise<{ id: string; decision: string }>;
  }
  async listEvidence(claim: Claim, run: Run): Promise<Evidence[]> {
    const result = await this.request(`/internal/runs/${run.id}/evidence`, "GET", undefined, undefined, claim);
    return z.array(z.object({ id, stdout: z.string().nullable().optional(), stderr: z.string().nullable().optional(), tool_name: z.string().nullable().optional(), source_reference: z.string().nullable().optional(), evidence_key: z.string(), evidence_type: z.string(),
      exit_code: z.number().nullable().optional(), source_revision: z.string().nullable().optional(),
      actual_result: z.record(z.string(), z.unknown()).nullable().optional() })).parse(result);
  }
}
