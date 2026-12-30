"""Dispatch a fresh acceptance run. Never relay private API bodies to public logs."""
import http.client
import json
import os
import re
import secrets
import sys
import time

ROOT = "/repos/raimoren/ha-testlayer/actions"
WORKFLOW = "/workflows/check.yml"
REQUIRED = {"checks", "acceptance (stable)", "acceptance (dev)"}


def api(path, body=None):
    token = os.environ.get("TESTLAYER_ACTIONS")
    if not token:
        raise RuntimeError
    conn = http.client.HTTPSConnection("api.github.com", timeout=25)
    try:
        conn.request("POST" if body else "GET", ROOT + path,
                     json.dumps(body) if body else None, headers={
                         "Authorization": "Bearer " + token,
                         "Accept": "application/vnd.github+json",
                         "Content-Type": "application/json",
                         "User-Agent": "LightLayer-CI"})
        response = conn.getresponse()
        if response.status not in (200, 204):
            raise RuntimeError
        return json.loads(response.read() or b"{}")
    finally:
        conn.close()


def verify(sha, request=api, pause=time.sleep, attempts=105):
    if not re.fullmatch("[a-f0-9]{40}", sha):
        return False
    marker = secrets.token_hex(16)
    request(WORKFLOW + "/dispatches", {"ref": "develop", "inputs": {
        "candidate": sha, "request_id": marker}})
    run_id = None
    for _ in range(attempts):
        pause(15)
        if run_id is None:
            runs = request(WORKFLOW + "/runs?event=workflow_dispatch&branch=develop&per_page=50")
            run = next((r for r in runs["workflow_runs"]
                        if r["display_title"] == f"Acceptance {sha} {marker}"), None)
            if not run:
                continue
            run_id = int(run["id"])
        else:
            run = request(f"/runs/{run_id}")
        if (run["event"] != "workflow_dispatch" or run["head_branch"] != "develop"
                or run["path"] != ".github/workflows/check.yml"
                or run["display_title"] != f"Acceptance {sha} {marker}"):
            return False
        if run["status"] != "completed":
            continue
        if run["conclusion"] != "success":
            return False
        jobs = request(f"/runs/{run_id}/jobs?per_page=100")["jobs"]
        return all([j["conclusion"] for j in jobs if j["name"] == name] == ["success"]
                   for name in REQUIRED)
    return False


if __name__ == "__main__":
    try:
        passed = verify(os.environ["GITHUB_SHA"])
    except Exception:
        sys.exit("Cannot verify acceptance. Check Actions permission, expiry and workflow availability.")
    if not passed:
        sys.exit("Acceptance failed, timed out or did not cover both Core versions.")
    print("Both Home Assistant targets passed for", os.environ["GITHUB_SHA"])
