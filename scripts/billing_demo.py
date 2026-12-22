"""Prepare a standalone synthetic Node Billing checkout and register only in a fresh demo session."""
import re
import subprocess
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
CHECKOUT = ROOT / "artifacts/billing-repair"
SOURCE = ROOT / "examples/NodeBilling"


def fixture():
    return {
        "package.json": (SOURCE / "package.json").read_text(),
        "src/invoice.js": (SOURCE / "src/invoice.js").read_text(),
        "tests/reproduction/invoice.test.js": (SOURCE / "tests/invoice.test.js").read_text().replace("../src/", "../../src/"),
        "tests/protected/billing.test.js": """import test from "node:test";
import assert from "node:assert/strict";
import { calculateTotal } from "../../src/invoice.js";

test("empty invoice is zero", () => assert.equal(calculateTotal([]), 0));
test("sum multiple stable prices", () => assert.equal(calculateTotal([
  { quantity: 3, unitPrice: 5, currentPrice: 5 },
  { quantity: 1, unitPrice: 7, currentPrice: 7 },
]), 22));
""",
        ".gitignore": ".scannerwork/\n.sonar/\nnode_modules/\n",
        "sonar-project.properties": "sonar.sources=src\nsonar.tests=tests\nsonar.sourceEncoding=UTF-8\n",
    }


def git(*args):
    return subprocess.check_output(["git", "-C", str(CHECKOUT), *args], text=True).strip()


def prepare():
    CHECKOUT.mkdir(parents=True, exist_ok=False)
    files = fixture()
    for name, content in files.items():
        path = CHECKOUT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf8")
    git("init", "-q", "-b", "main")
    git("add", "--", *files)
    git("-c", "user.name=PromiseGate Demo", "-c", "user.email=demo@example.invalid", "commit", "-qm", "Add synthetic billing reproduction and protected tests")
    print(CHECKOUT)


def register(repo, tenant, organization, password):
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_][A-Za-z0-9._-]*", repo) or "minierp" in repo.lower():
        raise ValueError("Supply the dedicated billing demo owner/repository")
    url = "https://github.com/" + repo
    if (git("remote", "get-url", "origin").removesuffix(".git") != url or git("status", "--porcelain")
            or git("branch", "--show-current") != "main" or set(git("ls-files").splitlines()) != set(fixture())
            or any((CHECKOUT / path).read_text() != content for path, content in fixture().items())):
        raise ValueError("Expected an unchanged billing demo checkout and matching GitHub origin")
    with httpx.Client(base_url="http://127.0.0.1:18000/api/v1/", trust_env=False) as client:
        def post(path, **payload):
            res = client.post(path, json=payload)
            res.raise_for_status()
            return res.json()["data"]

        token = post("auth/login", email="admin@promisegate.example.com", password=password)["access_token"]
        client.headers["Authorization"] = "Bearer " + token
        project = post(f"organizations/{organization}/projects", organization_id=organization, project_code="BILLINGFIX",
                       name="Billing Repair Demo", execution_policy="BUG_FIX_ONLY")["id"]
        base = f"organizations/projects/{project}"
        post(f"{base}/customers", customer_tenant_id=tenant)
        workspace = CHECKOUT.relative_to(ROOT).as_posix()
        repository = post(f"{base}/repositories", provider="GITHUB", repository_name="Billing demo",
                          repository_url=url, workspace_reference=workspace, default_branch="main")
        post(f"{base}/execution-profiles", repository_id=repository["id"], runner_type="NPM_TEST",
             executable_reference="node", working_directory=workspace, approved_test_roots=["tests"],
             approved_command_templates=["node --test {selector}"], allowed_source_roots=["src"],
             protected_paths=["tests", ".github", "package.json", "sonar-project.properties", ".gitignore"])
        rule = "Historical invoice totals must use each line's quantity and recorded unitPrice, never currentPrice."
        requirement = post("requirements", requirement_key="BILLINGFIX-PRICE", project_id=project, scope="PROJECT",
                           title="Preserve historical invoice prices", description=rule, business_rule=rule,
                           module="Invoices", expected_behavior="Two items recorded at 10 total 20 even if the catalog price is 12.",
                           acceptance_criteria=["Use recorded prices", "Sum all lines", "An empty invoice totals zero"],
                           source_type="ADMIN_DEFINED")
        post("requirements/" + requirement["id"] + "/approve", notes="Synthetic billing demonstration only")
        print("Billing Repair Demo project ID", project, flush=True)


if __name__ == "__main__":
    if sys.argv[1:] != ["prepare"]:
        raise SystemExit("Usage: python scripts/billing_demo.py prepare")
    prepare()
