"""Require SonarCloud Automatic Analysis for the exact GitHub revision."""
import os
import time
from pathlib import Path

import httpx


def gate_status(get, project, sha, pr, branch):
    if pr:
        pulls = get("project_pull_requests/list", project=project)["pullRequests"]
        for pull in pulls:
            if pull["key"] == pr and pull.get("commit", {}).get("sha") == sha:
                return pull["status"]["qualityGateStatus"]
        return None

    analyses = get("project_analyses/search", project=project, branch=branch, ps=100)["analyses"]
    for analysis in analyses:
        if analysis.get("revision") == sha:
            gate = get("qualitygates/project_status", analysisId=analysis["key"])
            return gate["projectStatus"]["status"]
    return None


def main():
    properties = Path(__file__).resolve().parents[1] / "sonar-project.properties"
    project = next(line.split("=", 1)[1].strip() for line in properties.read_text().splitlines()
                   if line.startswith("sonar.projectKey="))
    sha = os.environ["EXPECTED_SHA"]
    pr = os.environ.get("PR_NUMBER", "")
    if not sha or (os.environ["GITHUB_EVENT_NAME"] == "pull_request" and not pr):
        raise SystemExit("Missing revision or pull request number")
    token = os.environ["SONAR_TOKEN"]
    if not token:
        raise SystemExit("Missing SonarCloud credential")
    with httpx.Client(base_url="https://sonarcloud.io/api/", timeout=15,
                      headers={"Authorization": f"Bearer {token}"}) as client:
        def get(path, **params):
            response = client.get(path, params=params)
            response.raise_for_status()
            return response.json()

        for attempt in range(24):
            try:
                status = gate_status(get, project, sha, pr, os.environ["GITHUB_REF_NAME"])
            except httpx.TransportError:
                status = None
            if status == "OK":
                print(f"SonarCloud quality gate OK for {sha}")
                return
            if status is not None:
                raise SystemExit(f"SonarCloud quality gate {status} for {sha}")
            if attempt < 23:
                time.sleep(10)
    raise SystemExit(f"No matching SonarCloud analysis for {sha}")


if __name__ == "__main__":
    main()
