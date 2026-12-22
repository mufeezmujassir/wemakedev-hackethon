"""Supervise a local, investigation-only Omega worker and report durable outcomes."""
import argparse
import json
import os
import re
import sqlite3
import subprocess
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def now():
    return datetime.now(UTC).isoformat()


def report(folder):
    with sqlite3.connect((folder / "pg.db").as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        queries = {
            "jobs": "select id,status,attempt_count,error_code,scheduled_at,completed_at,json_extract(result_payload,'$.outcome') outcome from agent_jobs",
            "investigations": "select id,job_id,status,current_stage,recovery_count,started_at,finished_at,json_extract(result,'$.outcome') outcome from agent_runs",
            "steps": "select run_id,step_key,attempt_number,status,started_at,finished_at from agent_execution_steps",
            "gates": "select investigation_run_id,evaluation_type,decision,blocking_reasons from promise_gate_evaluations",
            "repairs": "select job_id,status,final_outcome,candidate_revision,post_repair_gate_id from repair_runs",
        }
        summary = {key: [dict(row) for row in db.execute(query)] for key, query in queries.items()}
    summary["job_counts"] = dict(Counter(row["status"] for row in summary["jobs"]))
    summary["sessions"] = [json.loads(line) for line in (folder / "uptime.jsonl").read_text().splitlines()] if (folder / "uptime.jsonl").exists() else []
    output = folder / "morning.json"
    output.write_text(json.dumps(summary, indent=2))
    print(output)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("mode", choices=["report", "night", "job", "watch"])
    parser.add_argument("--id", type=UUID)
    args = parser.parse_args()
    folder = args.folder.resolve()
    if folder.parent != ROOT / "artifacts" or not re.fullmatch("demo-[a-f0-9]{10}", folder.name) or not (folder / "pg.db").is_file():
        parser.error("Use the folder printed by scripts/demo.py")
    if args.mode == "report":
        report(folder)
        return
    if args.mode == "job" and not args.id:
        parser.error("--id is required for one job")
    stop = folder / "stop-worker"
    if stop.exists() or (folder / "stop").exists():
        parser.error("Session stopped. Use a running demonstration")
    base = "http://127.0.0.1:18000"
    token = os.environ.get("INTERNAL_API_TOKEN") or dotenv_values(ROOT / ".env").get("INTERNAL_API_TOKEN")
    with httpx.Client(trust_env=False) as client:
        response = client.get(base + "/api/v1/internal/jobs/pending", headers={"X-Internal-Token": token})
        response.raise_for_status()
        pending = {UUID(row["id"]) for row in response.json()["data"]}
    with sqlite3.connect((folder / "pg.db").as_uri() + "?mode=ro", uri=True) as db:
        known = {UUID(row[0]) for row in db.execute("select id from agent_jobs")}
    if (not pending and args.mode != "watch") or not pending <= known or (args.id and args.id not in pending):
        parser.error("No matching pending work. Check session, job ID and lease expiry")
    worker = folder.name
    env = dict(os.environ, BACKEND_BASE_URL=base, OMEGA_WORKER_ID=worker,
               OMEGA_MODEL="openrouter:openrouter/free", OMEGA_SQLITE_PATH=str(folder / "journal.sqlite"),
               ALLOW_ISOLATED_REPAIR="false", ALLOW_AUTONOMOUS_PR_CREATION="false",
               OMEGA_SUBMITTED_ONLY="true" if args.mode == "watch" else "false",
               OMEGA_JOB_ID=str(args.id) if args.id else "", OMEGA_HEARTBEAT_INTERVAL_MS="15000")
    start = time.monotonic()
    process = subprocess.Popen(["node", "--import", "tsx", "src/index.ts"], cwd=ROOT / "apps/omega-worker", env=env)

    def stamp(event):
        record = {"timestamp": now(), "event": event, "pid": process.pid, "elapsed_seconds": round(time.monotonic()-start, 2),
                      "exit_code": process.poll()}
        with (folder / "uptime.jsonl").open("a") as log:
            print(json.dumps(record), file=log, flush=True)
        print(record, flush=True)

    try:
        stamp("started")
        next_sample = 60
        while process.poll() is None and not stop.exists() and not (folder / "stop").exists():
            elapsed = time.monotonic() - start
            if args.mode != "watch" and elapsed >= 21600:
                break
            if elapsed >= next_sample:
                stamp("alive")
                next_sample += 60
            if args.id:
                with sqlite3.connect((folder / "pg.db").as_uri() + "?mode=ro", uri=True) as db:
                    if db.execute("select status from agent_jobs where id=?", (args.id.hex,)).fetchone()[0] in ("FAILED", "COMPLETED"):
                        time.sleep(1)
                        break
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait()
        stamp("stopped")
        report(folder)


if __name__ == "__main__":
    main()
