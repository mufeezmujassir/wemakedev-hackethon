# Synthetic Tirion repair demonstration

This demonstration uses the separate private repository mufeezmujassir/promisegate-billing-demo. It is isolated from MiniERP. The three MiniERP benchmark defects and their tests are not part of this repair path.

## Terminal 1 — start the isolated services

~~~powershell
Set-Location D:\promisegate-ai
$env:PROMISEGATE_SEED_PASSWORD = Read-Host 'Choose a disposable administrator password of at least 16 characters' -MaskInput
.\.venv\Scripts\python.exe scripts/demo.py
~~~

Keep the first printed artifacts\demo-... folder. The launcher uses fresh SQLite databases.

## Terminal 2 — prepare the synthetic checkout

~~~powershell
Set-Location D:\promisegate-ai
.\.venv\Scripts\python.exe scripts/billing_demo.py prepare
Set-Location D:\promisegate-ai\artifacts\billing-repair
git remote add origin https://github.com/mufeezmujassir/promisegate-billing-demo.git
git push -u origin main
~~~

An administrator registers the checkout through the dashboard as a GITHUB repository, selects branch main, uses artifacts/billing-repair as the managed workspace, and approves the Node test profile with tests as the test root and src as the source root. The project must have an approved BILLINGFIX-PRICE requirement. scripts/billing_demo.py prepare creates the files and scripts/demo.py --billing-repo ... performs this registration automatically in a fresh demo session.

## Terminal 3 — run the repair worker

~~~powershell
Set-Location D:\promisegate-ai
$env:PROMISEGATE_GITHUB_TOKEN = gh auth token
$env:REPAIR_SONAR_TOKEN = (Get-Content .env | Select-String '^SONAR_TOKEN=').Line.Split('=',2)[1]
.\.venv\Scripts\python.exe scripts/repair_worker.py --project <BILLING_PROJECT_UUID> --repo mufeezmujassir/promisegate-billing-demo --sonar-org mufeezmujassir --sonar-project mufeezmujassir_promisegate-billing-demo-candidates --publish-draft

For an explicitly approved MiniERP repair project, use the same bounded worker with
`--target minierp` and a connected private GitHub repository:

```powershell
.\.venv\Scripts\python.exe scripts/repair_worker.py --target minierp --project <MINIERP_PROJECT_UUID> --repo <OWNER/MINIERP_REPO> --sonar-org <SONAR_ORG> --sonar-project <MINIERP_SONAR_PROJECT-candidates> --publish-draft
```
~~~

The worker requires Tirion's stored openrouter credential and uses z-ai/glm-5.3:free. It enables Tirion's required Windows sandbox, allows only the registered checkout, and publishes a draft PR only after the target test, protected tests, SonarCloud and the post-repair Promise Gate all pass. It never merges or deploys.

## Valid ticket

Title: Invoice total changes after catalog price update

Description: On a saved invoice, quantity 2 and recorded unit price 10 originally total 20. Change the catalog price to 12 and reopen the same invoice. The total becomes 24. This violates our historical invoice price requirement.

Expected behavior: The saved invoice stays at 20.

Actual behavior: The saved invoice displays 24.

Expected result: SUSPECTED_BUG, reproduction, Tirion edit to src/invoice.js, protected tests, candidate gate and a draft GitHub PR.

## Invalid ticket

Title: Add a new loyalty discount

Description: Please introduce a brand new 10% loyalty discount for future invoices. We have never had this feature. This is a new feature request.

Expected behavior: New loyalty customers should receive a 10% discount.

Actual behavior: No loyalty discount exists today.

Expected result: FEATURE_NOT_AUTHORIZED, with no reproduction, repair, Tirion execution or PR.

If OpenRouter reports HTTP 429, wait for the provider cooldown and resubmit the same valid ticket. The worker records bounded deferrals and stops after the configured retry limit. A rate-limited run must remain blocked.
