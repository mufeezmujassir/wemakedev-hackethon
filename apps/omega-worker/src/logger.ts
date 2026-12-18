import { appendFile, mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import type { WorkerConfig } from "./config.js";

export type WorkerEvent = {
  timestamp: string;
  event_type: string;
  worker_id: string;
  job_id?: string;
  ticket_id?: string;
  run_id?: string;
  agent_name?: string;
  stage?: string;
  status?: string;
  duration_ms?: number;
  correlation_id?: string;
  [key: string]: string | number | boolean | null | undefined;
};

export function createLogger(config: WorkerConfig) {
  const logPath = resolve(config.projectRoot, "runs", `omega-worker-${config.workerId}.jsonl`);
  let pending = Promise.resolve();

  return {
    path: logPath,
    write(eventType: string, fields: Omit<WorkerEvent, "timestamp" | "event_type" | "worker_id"> = {}) {
      const event: WorkerEvent = {
        timestamp: new Date().toISOString(),
        event_type: eventType,
        worker_id: config.workerId,
        ...fields,
      };
      const line = `${JSON.stringify(event)}\n`;
      console.log(line.trimEnd());
      pending = pending.then(async () => {
        await mkdir(resolve(config.projectRoot, "runs"), { recursive: true });
        await appendFile(logPath, line, "utf8");
      });
      return pending;
    },
    async close() {
      await pending;
    },
  };
}
