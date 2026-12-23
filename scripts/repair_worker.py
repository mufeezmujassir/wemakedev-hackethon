"""Run submitted tickets for an approved Billing or MiniERP project."""
import argparse
import os
import re
import shutil
import subprocess
from pathlib import Path
from uuid import UUID

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "apps/omega-worker"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True, type=UUID)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--sonar-org", required=True)
    parser.add_argument("--sonar-project", required=True)
    parser.add_argument("--publish-draft", action="store_true", required=True)
    parser.add_argument("--target", choices=("billing", "minierp"), default="billing")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_][A-Za-z0-9._-]*", args.repo):
        parser.error("Use a valid GitHub owner/repository")
    if args.target == "billing" and "minierp" in args.repo.lower():
        parser.error("Billing repairs must use the approved standalone billing repository")
    if not args.sonar_project.endswith("-candidates"):
        parser.error("Use a dedicated private Sonar project ending in -candidates")
    token = os.getenv("PROMISEGATE_GITHUB_TOKEN")
    sonar = os.getenv("REPAIR_SONAR_TOKEN")
    if not token or not sonar:
        parser.error("Set PROMISEGATE_GITHUB_TOKEN and REPAIR_SONAR_TOKEN in this terminal")
    scanner = ROOT / "artifacts/repair-scanner/node_modules/@sonar/scan/bin/sonar-scanner.js"
    tirion = shutil.which("tirion")
    model_key = (os.getenv("OMEGA_MODEL_API_KEY") or dotenv_values(ROOT / ".env").get("OMEGA_MODEL_API_KEY")
                 or dotenv_values(WORKER / ".env").get("OMEGA_MODEL_API_KEY"))
    if not tirion or not scanner.is_file() or not model_key:
        parser.error("Install Tirion and the scanner, and configure OMEGA_MODEL_API_KEY")
    auth = subprocess.run([tirion, "auth", "status"], capture_output=True, text=True, timeout=60, check=True)
    profile = next((row for row in auth.stdout.splitlines() if row.strip().startswith("openrouter ")), "")
    if not profile or "not configured" in profile.lower():
        parser.error("Configure the free provider with tirion auth set openrouter before starting this worker")
    target_env = {
        "TARGET_REPO_PATH": "examples/MiniERP" if args.target == "minierp" else "examples/NodeBilling",
        "OMEGA_PYTHON": ".venv/Scripts/python.exe" if args.target == "minierp" else os.getenv("OMEGA_PYTHON", ".venv/Scripts/python.exe"),
    }
    env = dict(os.environ, BACKEND_BASE_URL="http://127.0.0.1:18000", OMEGA_MODEL="openrouter:openrouter/free",
               OMEGA_PROJECT_ID=str(args.project), OMEGA_JOB_ID="", OMEGA_SUBMITTED_ONLY="true",
               OMEGA_WORKER_ID=f"{args.target}-repair-{args.project.hex}", OMEGA_HEARTBEAT_INTERVAL_MS="15000",
               OMEGA_JOB_TIMEOUT_MS="900000", TIRION_REPAIR_TIMEOUT_MS="300000", OMEGA_SQLITE_PATH=f"artifacts/{args.project.hex}/journal.sqlite",
               TIRION_BUILD_PROVIDER_PROFILE="openrouter-2", TIRION_BUILD_BASE_MODEL="z-ai/glm-5.3:free",
               TIRION_EXECUTABLE=tirion, ALLOW_ISOLATED_REPAIR="true",
               REPAIR_DEDICATED_SONAR_PROJECT="true", REPAIR_SONAR_PROJECT=args.sonar_project, REPAIR_SONAR_ORGANIZATION=args.sonar_org,
               SONARQUBE_SCANNER=str(scanner), ALLOW_AUTONOMOUS_PR_CREATION="true", PROMISEGATE_REPAIR_REPO=args.repo,
               **target_env)
    cache = ROOT / "artifacts/scanner-home"
    if cache.is_dir():
        env["REPAIR_SONAR_CACHE"] = str(cache)
    process = subprocess.Popen(["node", "--import", "tsx", "src/index.ts"], cwd=WORKER, env=env)
    try:
        raise SystemExit(process.wait())
    except KeyboardInterrupt:
        if process.poll() is None:
            process.terminate()
        process.wait()


if __name__ == "__main__":
    main()
