"""CI-only verification against the disposable loopback staging deployment."""
import argparse
from pathlib import Path

import httpx

from bridge.staging import read_private_json, simulate


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--phase",choices=("create","recover"),required=True)
    parser.add_argument("--directory",type=Path,default=Path("deploy/runtime"))
    args=parser.parse_args()
    owner=read_private_json(args.directory/"owner.json")
    worker=read_private_json(args.directory/"worker.json")
    auth={"Authorization":"Bearer "+owner["token"]}
    with httpx.Client(base_url=owner["url"],timeout=10,trust_env=False) as client:
        assert client.get("/healthz").json()=={"status":"ok"}
        assert client.get("/projects").status_code==401
        assert client.get("/projects",headers={"Authorization":"Bearer "+worker["token"]}).status_code==403
        if args.phase=="create":
            body={"server":"staging-local","project":"simulation","request_key":"ci-staging-v1",
                  "instruction":"simulated smoke test only","deadline_seconds":300}
            response=client.post("/jobs",json=body,headers=auth)
            response.raise_for_status()
            job=response.json()["id"]
            assert simulate(args.directory/"worker.json")
            assert client.get("/jobs/"+job,headers=auth).json()["report"]["verification"]=="not_verified"
        history=client.get("/jobs",params={"server":"staging-local","project":"simulation"},headers=auth)
        history.raise_for_status()
        item=history.json()["jobs"][0]
        assert item["state"]=="succeeded"
        report=client.get("/jobs/"+item["id"],headers=auth).json()["report"]
        assert report["evidence"]==["simulated only; no external action"]
    print("PASS: "+args.phase+" — loopback authorization, simulated report, persisted history")


if __name__=="__main__":
    main()
