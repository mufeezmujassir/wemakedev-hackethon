# PromiseGate AI on Windows

Use PowerShell 7. Start in D:\promisegate-ai. The synthetic launcher creates new databases on each start. Leave existing services, .env files and data alone. Do not expose the loopback services or share logs containing credentials.

## Install and configure

Use Git, Python 3.12, Node 24 with npm, Chrome, GitHub CLI and Omega CLI 1.4.2. Tirion 0.5.0.983 is optional for investigation. In a new checkout run the following once.

~~~powershell
Set-Location D:\promisegate-ai
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r apps/backend/requirements.txt
foreach ($dir in 'apps/frontend','apps/omega-worker','examples/MiniERP/frontend') {
  Push-Location $dir
  npm.cmd ci
  Pop-Location
}
omega.cmd --version
~~~

The existing checkout already has dependencies. Create missing root and worker .env files from their adjacent .env.example only if absent. Configure distinct private JWT_SECRET and INTERNAL_API_TOKEN values of at least 32 characters in the root. The backend and worker must use the same internal token. Provide OMEGA_MODEL_API_KEY in apps/omega-worker/.env. Use OMEGA_MODEL=openrouter:openrouter/free, LLM_PROVIDER=openrouter and LLM_MODEL=openrouter/free. Set ALLOW_AUTONOMOUS_PR_CREATION=false and ALLOW_ISOLATED_REPAIR=false. Process values take precedence over root and then worker files. Remove unintended empty shell overrides. Never print environment dumps. Keep secrets out of VITE variables.

## Start all four local services

~~~powershell
Set-Location D:\promisegate-ai
$env:PROMISEGATE_SEED_PASSWORD = Read-Host 'Choose a disposable administrator password of at least 16 characters' -MaskInput
.\.venv\Scripts\python.exe scripts/demo.py
~~~

For automatic investigation, append `--watch` to the demo command. Use only synthetic tickets and approved demo sources with the free OpenRouter model. This mode skips seeded jobs and disables repairs and PR creation. Do not start a second shift in the same session. For an invoice example select Invoices, title it “Invoice quantity mismatch” and enter “Two units at 1500 and three at 2200 should total 9600. Invoice displays 3700.” Check the investigation evidence and gate in the dashboard. A passed gate records eligibility only. Reloading the dashboard requires sign-in again.

Keep this terminal open. Copy the first line, a new artifacts\demo-... directory. The launcher runs Alembic once and seeds twice for each fresh database (one migration pass and two seed passes), logs in a synthetic customer on the server and maps RETAIL_A. The short-lived support token expires after about 15 minutes. Submit tickets early. Restarting creates a fresh session. Keep the old folder for evidence. If ports are busy, stop only your own previous demo.

| Component and working directory | Child command launched with the script's environment | Ready signal and URL |
|---|---|---|
| apps/backend | python -m uvicorn app.main:app --host 127.0.0.1 --port 18000 | Uvicorn running, http://127.0.0.1:18000/docs |
| examples/MiniERP | python -m uvicorn app.main:app --host 127.0.0.1 --port 18001 | Uvicorn running, http://127.0.0.1:18001/docs |
| apps/frontend | node node_modules/vite/bin/vite.js --host 127.0.0.1 --strictPort --port 15173 | Vite ready, http://127.0.0.1:15173 |
| examples/MiniERP/frontend | node node_modules/vite/bin/vite.js --host 127.0.0.1 --strictPort --port 15174 | Vite ready, http://127.0.0.1:15174 |

Use the launcher for these commands. It sets DATABASE_URL, MINIERP_DATABASE_URL, both frontend API URLs, CORS and the server-only support token. A direct npm start in the worker would use its configured backend, potentially historical data. Use the targeted launcher below instead.

Sign in to PromiseGate as admin@promisegate.example.com with the session password. In MiniERP use retail_a.staff@example.com and the existing local DEMO_PASSWORD in examples/MiniERP/app/seed.py. Use Help & support → Report new issue → Invoices. Submit a new loyalty discount request. Separately report two units at 1500 plus three at 2200 displaying 3700 instead of 9600. Look for a return to Support and HTTP 201 from PromiseGate. Do not edit or dispatch fixes for the benchmark.

## Run one ticket

In terminal two select the folder printed in terminal one. The report includes all jobs in this session, including seeded ones.

~~~powershell
Set-Location D:\promisegate-ai
$demo = Read-Host 'Paste the full demo folder'
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py scripts/shift.py $demo report
& $py -c "import sqlite3,sys,uuid; db=sqlite3.connect(sys.argv[1]); print([(str(uuid.UUID(i)),t,s) for i,t,s in db.execute('select j.id,t.title,j.status from agent_jobs j join tickets t on t.id=j.ticket_id order by j.created_at desc')])" "$demo/pg.db"
$job = Read-Host 'Paste one pending synthetic job UUID'
& $py scripts/shift.py $demo job --id $job
~~~

Run only after approving the synthetic context and any example source sent to the free provider. The child uses node --import tsx src/index.ts in apps/omega-worker. Expect WORKER_STARTED and JOB_CLAIMED. The launcher limits selection to the given UUID on the pending page. For a feature-only run set $env:OMEGA_MODEL_CALL_BUDGET='1' first. Remove that shell override before multi-agent investigation. HTTP 401 means check the relevant worker or model credential, 403 means verify account access, 413 means reduce input, 429 means honor Retry-After. Do not switch to paid fallback. A terminal failed job needs examination before any authorized retry.

In Support tickets open the ticket and inspect Agent workflows. Compare run ID, current stage, steps and gate records with Repairs & PRs. For detailed inspection use backend /docs, POST /api/v1/auth/login and the authenticated GET endpoints /api/v1/agent-runs, /api/v1/agent-runs/{run_id}, /steps and /evidence under that run, /api/v1/promise-gates and /api/v1/repair-runs. Keep authorization off-camera. Inspect input_snapshot, output_summary, source_reference, tool_name and result. The local morning.json omits text and credentials.

## Connect another project

Use a dedicated restricted worker host for trusted checkouts. An organization administrator creates a project under Projects & repositories → New project or repository. Choose Register repository for that project. Supply GITHUB, a credential-free HTTPS URL, the actual branch and a clean standalone checkout relative to the managed root. Example preparation after permission is granted follows.

~~~powershell
Set-Location D:\promisegate-ai
gh auth status
gh auth login
$repo = Read-Host 'Approved owner/repository'
gh repo view $repo --json nameWithOwner,viewerPermission,defaultBranchRef
gh repo clone $repo worktrees/approved-project
git -C worktrees/approved-project status -sb
~~~

Skip login when already authenticated. Enter worktrees/approved-project as workspace reference. Use one active repository per project. Choose Approve execution profile, select the same project and repository, then Python / pytest or Node / node --test. Enter reviewed relative directories such as src and tests. Saving creates a version. Only a clean matching origin and branch may run. No browser OAuth or automatic cloning is provided. Register a linked customer in Customers & members. Propose a project requirement, have an authorized reviewer approve it through the requirements API, and submit a ticket selecting that project and customer. Repeat for each project. Do not use a live organization repo until source sharing and isolated execution are approved.

## Studio and recovery

~~~powershell
Set-Location D:\promisegate-ai\apps\omega-worker
omega.cmd dev --project . --host 127.0.0.1 --port 18787 --no-open --reload off
~~~

Expect two ready entries. Open the private terminal link at http://127.0.0.1:18787 and keep its key private. If asked, use the local .omega/studio.key. The workflow and agent entries are generated echo examples. There is no selectable PromiseGate runtime entry. The SDK durable entrypoint is created inside a leased job and uses a separate SQLite journal. Studio's declarative workflow or team loader cannot inspect that running closure by loading the JSON. Use the dashboard and the per-run endpoints above for the real three agents. Do not present the scaffold as a run.

For the interruption demonstration start a fresh job and watch its terminal for the worker PID printed by shift.py. In another shell set $demo to the same folder and inspect the journal. Stop only the child PID after context succeeds and while triage is running.

~~~powershell
Set-Location D:\promisegate-ai
$demo = Read-Host 'Full demo folder'
.\.venv\Scripts\python.exe -c "import sqlite3,sys;print(sqlite3.connect(sys.argv[1]).execute('select record_id,step_id,status,updated_at from omega_durable_task_journal').fetchall())" "$demo/journal.sqlite"
$workerPid = [int](Read-Host 'Child PID printed by the supervisor')
Get-Process -Id $workerPid
Stop-Process -Id $workerPid
~~~

Wait for the 60-second demo lease to expire. In terminal two rerun the same job command with the same folder and ID. Confirm one run ID, increased recovery_count and no repeated completed steps. A completed job is no longer claimable. Preserve the original database and journal.

## Six-hour supervision and shutdown

Use a fresh synthetic session with enough authorized work. Do not leave unrelated tickets in the queue. The night command processes the whole demo queue. Keep Windows awake and connected. It stops at six hours or on early process exit. A quiet polling period does not establish six hours of agent work.

~~~powershell
Set-Location D:\promisegate-ai
$demo = Read-Host 'Full demo folder'
.\.venv\Scripts\python.exe scripts/shift.py $demo night
Get-Content "$demo/morning.json"
Get-Content "$demo/uptime.jsonl" -Tail 3
~~~

To stop early use New-Item -ItemType File "$demo/stop-worker" in a separate terminal. The supervisor terminates only its child, so an active job may require lease recovery. Use Ctrl+C for Studio and the demo launcher when finished. Review runs/omega-worker-<demo-folder-name>.jsonl alongside the session files. Save a redacted log in runs/ for submission after verifying actual duration and activity. Raw JSONL is ignored. Never publish the databases or raw prompts.

## Tirion, SonarCloud and GitHub

~~~powershell
Set-Location D:\promisegate-ai
tirion --version
tirion auth status
tirion auth login
tirion providers list
tirion providers models --help
tirion --help
gh run list --workflow backend.yml --branch main --limit 5
~~~

Use login only for an approved profile. Choose its exact model in Tirion with --build-provider-profile and --build-base-model or its saved Build defaults. Verify the profile inside the restricted environment. The runner sends the prompt via stdin and uses workspace access, fail-on-ask, timeout, ephemeral JSONL and a request cap. See src/repair/tirion-runner.ts. A bare worktree cannot contain an external agent. Both demo modes force repairs and PRs off. For a separately authorized standalone project, only inside a disposable VM with limited filesystem, network and credentials, configure TIRION_EXECUTABLE, ALLOW_ISOLATED_REPAIR=true and the trusted SONARQUBE_SCANNER wrapper. Check a passed PRE_REPAIR gate, actual attempts and candidate evidence. No such live execution was established here. The scanner must supply a trusted task ID and matching tree hash in .sonarqube/quality-gate.json. An ordinary scanner alone does not supply this custom file.

The official CI workflow requires a SonarCloud gate for the PR head or pushed commit. The project uses Automatic Analysis. The workflow checks the exact revision and fails if the result is absent, stale or unsuccessful. Local coverage reports are generated separately and are not imported by Automatic Analysis. If the project administrator migrates to CI scanning, disable Automatic Analysis in SonarCloud and set the GitHub repository variable SONAR_ANALYSIS_MODE to ci to run the scanner and its gate action together. Only after external analysis approval and CI credentials are ready, run gh workflow run backend.yml --ref main on a reviewed published revision, followed by gh run list and gh run view with its ID. A local edit cannot affect the remote gate until reviewed and published. Never infer candidate success from main. No automatic PR adapter is configured.
