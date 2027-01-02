"""GitHub CI-only logical recovery acceptance check; simulation data only."""
import argparse
import json
import os
from pathlib import Path

import httpx

from bridge.staging import read_private_json, _write_private
from bridge.simulator import run_once

DIRECTORY = Path("deploy/runtime")


def auth(token):
    return {"Authorization": "Bearer " + token}


def prepare(client, owner, admin):
    """Create dynamic grants and revocations before taking the snapshot."""
    enrolled = client.post("/admin/servers/enroll", headers=auth(admin), json={
        "server": "recovery-test", "projects": ["site"]
    })
    enrolled.raise_for_status()
    old = enrolled.json()["worker_token"]
    rotated = client.post("/admin/servers/recovery-test/rotate-worker",
                          headers=auth(admin), json={})
    rotated.raise_for_status()
    replacement = rotated.json()["worker_token"]
    disabled = client.post("/servers/staging-local/disable", headers=auth(owner))
    disabled.raise_for_status()
    _write_private(DIRECTORY/"recovery.json", json.dumps({"old":old,"replacement":replacement}))


def verify(client, owner, seed, keys):
    """Assert restored authorization state and previously committed job history."""
    projects = client.get("/projects", headers=auth(owner))
    projects.raise_for_status()
    assert {"server":"recovery-test","project":"site"} in projects.json()
    servers = client.get("/servers", headers=auth(owner))
    servers.raise_for_status()
    assert {r["server"]:r["status"] for r in servers.json()["servers"]}["staging-local"] == "disabled"
    for token in (seed, keys["old"]):
        assert client.post("/worker/heartbeat",headers=auth(token)).status_code==403
    assert client.post("/worker/heartbeat",headers=auth(keys["replacement"])).status_code==200

    history=client.get("/jobs",params={"server":"staging-local","project":"simulation"},headers=auth(owner))
    history.raise_for_status()
    job=history.json()["jobs"][0]
    assert job["state"]=="succeeded"
    report=client.get("/jobs/"+job["id"],headers=auth(owner))
    report.raise_for_status()
    assert report.json()["report"]["evidence"]==["simulated only; no external action"]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--phase",choices=("prepare","restore"),required=True)
    args=parser.parse_args()
    if os.environ.get("GITHUB_ACTIONS") != "true":
        parser.exit(1,"Disposable CI only; not a production restore procedure\n")
    owner=read_private_json(DIRECTORY/"owner.json")
    admin=read_private_json(DIRECTORY/"admin.json")
    seed=read_private_json(DIRECTORY/"worker.json")
    if any(c.get("mode")!="simulation_only" or c.get("url")!="http://127.0.0.1:8765"
           for c in (owner,admin,seed)):
        parser.exit(1,"Unexpected staging configuration\n")
    with httpx.Client(base_url=owner["url"],timeout=10,trust_env=False,follow_redirects=False) as client:
        if args.phase=="prepare":
            prepare(client,owner["token"],admin["token"])
        keys=read_private_json(DIRECTORY/"recovery.json")
        verify(client,owner["token"],seed["token"],keys)
        if args.phase=="restore":
            job=client.post("/jobs",headers=auth(owner["token"]),json={
                "server":"recovery-test","project":"site","request_key":"restore-test",
                "instruction":"simulated recovery verification","deadline_seconds":300})
            job.raise_for_status()
            assert run_once(client,auth(keys["replacement"]))
            report=client.get("/jobs/"+job.json()["id"],headers=auth(owner["token"]))
            report.raise_for_status()
            assert report.json()["state"]=="succeeded"
    print("PASS: "+args.phase+" — report, dynamic grant, revocation, replacement key")


if __name__=="__main__":
    main()
