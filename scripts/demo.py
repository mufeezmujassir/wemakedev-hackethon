"""Launch isolated synthetic services and optionally a read-only investigation worker."""
import argparse
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from uuid import UUID

import httpx

ROOT = Path(__file__).resolve().parents[1]
PG = ROOT / "apps/backend"
ERP = ROOT / "examples/MiniERP"
PY = sys.executable


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--billing-repo", help="Register the separate synthetic billing checkout as owner/repo")
    parser.add_argument("--watch", action="store_true", help="Investigate new synthetic tickets via free OpenRouter")
    args = parser.parse_args()
    if args.watch and args.billing_repo:
        parser.error("Use a dedicated project-scoped worker for billing")
    for port in (18000, 18001, 15173, 15174):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    folder = ROOT / "artifacts" / ("demo-" + secrets.token_hex(5))
    folder.mkdir(parents=True)
    print(folder, flush=True)
    password = os.environ.get("PROMISEGATE_SEED_PASSWORD") or secrets.token_urlsafe(32)
    base = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "SYSTEMROOT", "TEMP", "TMP", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "COMSPEC", "PATHEXT"
    }}
    pg = dict(base, DATABASE_URL="sqlite:///" + (folder / "pg.db").as_posix(),
              JWT_SECRET=secrets.token_hex(32), PROMISEGATE_SEED_PASSWORD=password,
              AGENT_JOB_LEASE_SECONDS="60", FRONTEND_URL="http://127.0.0.1:15173")
    if os.getenv("INTERNAL_API_TOKEN"):
        pg["INTERNAL_API_TOKEN"] = os.environ["INTERNAL_API_TOKEN"]
    erp = dict(base, PROMISEGATE_BASE_URL="http://127.0.0.1:18000", MINIERP_ALLOWED_ORIGINS="http://127.0.0.1:15174", MINIERP_DATABASE_URL="sqlite:///" + (folder / "erp.sqlite").as_posix(),
               MINIERP_JWT_SECRET=secrets.token_hex(32))
    children = []
    watcher = None
    def start(args, directory, env):
        children.append(subprocess.Popen(args, cwd=directory, env=env))
    try:
        for directory, env in [(PG, pg), (ERP, erp)]:
            for command in (["alembic", "upgrade", "head"], ["app.seed"], ["app.seed"]):
                subprocess.run([PY, "-m", *command], cwd=directory, env=env, check=True)
        with sqlite3.connect(folder / "pg.db") as db:
            tenant = db.execute("select id from tenants where slug='retail-a'").fetchone()[0]
            project = db.execute("select id from projects where project_code='MINIERP'").fetchone()[0]
        api = [PY, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port"]
        start([*api, "18000"], PG, pg)
        with httpx.Client(trust_env=False) as client:
            for _ in range(60):
                try:
                    response = client.post("http://127.0.0.1:18000/api/v1/auth/login",
                        json={"email": "retail.customer@retail-a.example.com", "password": password})
                    response.raise_for_status()
                    break
                except httpx.ConnectError:
                    time.sleep(.5)
            else:
                raise RuntimeError("Backend did not start")
        if args.billing_repo:
            from billing_demo import register
            with sqlite3.connect((folder / "pg.db").as_uri() + "?mode=ro", uri=True) as db:
                org = db.execute("select organization_id from projects where id=?", (project,)).fetchone()[0]
            register(args.billing_repo, str(UUID(tenant)), str(UUID(org)), password)
        erp.update(PROMISEGATE_SUPPORT_TOKEN=response.json()["data"]["access_token"],
                   PROMISEGATE_TENANT_MAP='{"RETAIL_A":"' + str(UUID(tenant)) + '"}',
                   PROMISEGATE_PROJECT_ID=str(UUID(project)))
        start([*api, "18001"], ERP, erp)
        for directory, port in [(ROOT / "apps/frontend", "15173"), (ERP / "frontend", "15174")]:
            start(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1",
                   "--strictPort", "--port", port], directory, dict(base, VITE_API_BASE_URL="http://127.0.0.1:18000/api/v1", VITE_MINIERP_API_BASE_URL="http://127.0.0.1:18001"))
        if args.watch:
            watcher = subprocess.Popen([PY, "scripts/shift.py", str(folder), "watch"], cwd=ROOT)
        while all(child.poll() is None for child in children) and not (folder / "stop").exists():
            if watcher and watcher.poll() is not None:
                raise RuntimeError("Ticket watcher exited. Check worker configuration.")
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        if watcher and watcher.poll() is None:
            (folder / "stop-worker").touch()
            watcher.wait(timeout=15)
        for child in children:
            if child.poll() is None:
                child.terminate()
            child.wait()


if __name__ == "__main__":
    main()
