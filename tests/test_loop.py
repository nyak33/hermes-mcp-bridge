"""M1 acceptance tests against a disposable PostgreSQL schema."""
import os
import secrets
import tempfile
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from bridge.api import create_app, Principal
from bridge.simulator import run_once


@pytest.fixture(scope="session")
def pg_dsn():
    if os.environ.get("BRIDGE_TEST_DSN"):
        yield os.environ["BRIDGE_TEST_DSN"]
    else:
        import pgserver
        with tempfile.TemporaryDirectory() as tmp:
            with pgserver.get_server(tmp, cleanup_mode="stop") as server:
                yield server.get_uri("postgres")


@pytest.fixture
def setup(pg_dsn):
    schema = "test_" + uuid4().hex
    with psycopg.connect(pg_dsn, autocommit=True) as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    dsn = make_conninfo(pg_dsn, options="-c search_path=" + schema)
    grants = {
        secrets.token_hex(32): Principal("owner", frozenset({("s1", "p1"), ("s1", "p2")})),
        secrets.token_hex(32): Principal("owner", frozenset({("s2", "p1")})),
        secrets.token_hex(32): Principal("worker", frozenset({("s1", "p1"), ("s1", "p2")})),
        secrets.token_hex(32): Principal("worker", frozenset({("s2", "p1")})),
    }
    owner, other, worker, worker2 = [
        {"Authorization": "Bearer " + x} for x in grants
    ]
    projects = [("s1", "p1"), ("s1", "p2"), ("s2", "p1")]
    app = create_app(dsn, projects, grants)
    try:
        with TestClient(app) as client:
            yield client, dsn, projects, grants, owner, other, worker, worker2
    finally:
        with psycopg.connect(pg_dsn, autocommit=True) as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def submit(client, owner, key="first", project="p1", server="s1", text="check test service"):
    return client.post("/jobs", headers=owner, json={
        "server": server, "project": project, "request_key": key,
        "instruction": text, "deadline_seconds": 300
    })


def claim(client, worker):
    return client.post("/worker/claim", headers=worker)


def status(client, owner, job):
    return client.get("/jobs/" + job, headers=owner)


def test_simulated_report_survives_restart(setup):
    c, dsn, projects, grants, owner, _, worker, _ = setup
    job = submit(c, owner).json()["id"]
    assert run_once(c, worker) is True
    result = status(c, owner, job).json()
    assert result["state"] == "succeeded"
    assert result["report"]["evidence"] == ["simulated only; no external action"]
    assert result["report"]["verification"] == "not_verified"
    with TestClient(create_app(dsn, projects, grants)) as fresh:
        assert status(fresh, owner, job).json() == result


def test_cross_server_and_role_denial(setup):
    c, _, _, _, owner, other, worker, worker2 = setup
    job = submit(c, owner).json()["id"]
    assert submit(c, other, server="s1").status_code == 403
    assert status(c, other, job).status_code == 404
    assert status(c, worker, job).status_code == 403
    assert claim(c, owner).status_code == 403
    assert claim(c, worker2).json() is None
    assert status(c, {}, job).status_code == 401
    assert c.get("/projects", headers=owner).json() == [
        {"server": "s1", "project": "p1"}, {"server": "s1", "project": "p2"}]


def test_idempotency_requires_same_payload(setup):
    c, _, _, _, owner, _, _, _ = setup
    one = submit(c, owner).json()["id"]
    assert submit(c, owner).json()["id"] == one
    assert submit(c, owner, text="different task").status_code == 409
    assert submit(c, owner, project="p2").json()["id"] != one


def test_concurrent_claim_only_once(setup):
    c, _, _, _, owner, _, worker, _ = setup
    job = submit(c, owner).json()["id"]
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: claim(c, worker).json(), range(2)))
    assert [x["id"] for x in results if x is not None] == [job]


def test_queued_cancel_not_executed(setup):
    c, _, _, _, owner, _, worker, _ = setup
    job = submit(c, owner).json()["id"]
    assert c.post(f"/jobs/{job}/cancel", headers=owner).json()["state"] == "cancelled"
    assert claim(c, worker).json() is None


def test_running_cancel_waits_for_worker(setup):
    c, _, _, _, owner, _, worker, _ = setup
    job = submit(c, owner).json()["id"]
    work = claim(c, worker).json()
    assert c.post(f"/jobs/{job}/cancel", headers=owner).json()["state"] == "cancel_requested"
    assert c.post(f"/worker/{job}/heartbeat", headers=worker,
                  json={"claim": work["claim"]}).json()["state"] == "cancel_requested"
    assert c.post(f"/worker/{job}/report", headers=worker, json={
        "claim": work["claim"], "outcome": "cancelled", "summary": "stopped",
        "evidence": [], "verification": "not_verified"
    }).json()["state"] == "cancelled"


def test_lease_expiry_is_uncertain_not_requeued(setup):
    c, dsn, _, _, owner, _, worker, _ = setup
    job = submit(c, owner).json()["id"]
    work = claim(c, worker).json()
    with psycopg.connect(dsn) as db:
        db.execute("UPDATE jobs SET lease_until=now()-interval '1 second' WHERE id=%s", (job,))
    assert status(c, owner, job).json()["state"] == "uncertain"
    assert claim(c, worker).json() is None
    assert c.post(f"/worker/{job}/report", headers=worker, json={
        "claim": work["claim"], "outcome": "succeeded", "summary": "late",
        "evidence": [], "verification": "not_verified"}).status_code == 409


def test_expired_unclaimed_job_remains_expired(setup):
    c, dsn, _, _, owner, _, worker, _ = setup
    job = submit(c, owner).json()["id"]
    with psycopg.connect(dsn) as db:
        db.execute("UPDATE jobs SET deadline=now()-interval '1 second' WHERE id=%s", (job,))
    assert claim(c, worker).json() is None
    assert status(c, owner, job).json()["state"] == "expired"


def test_report_bound_to_claim_and_worker(setup):
    c, _, _, _, owner, _, worker, worker2 = setup
    job = submit(c, owner).json()["id"]
    work = claim(c, worker).json()
    payload = {"claim": work["claim"], "outcome": "failed", "summary": "simulation failure",
               "evidence": [], "verification": "not_verified"}
    assert c.post(f"/worker/{job}/report", headers=worker2, json=payload).status_code == 404
    assert c.post(f"/worker/{job}/report", headers=worker,
                  json={**payload, "claim": "wrong"}).status_code == 409
    assert c.post(f"/worker/{job}/report", headers=worker, json=payload).json()["state"] == "failed"
    assert c.post(f"/worker/{job}/report", headers=worker, json=payload).status_code == 409


def test_invalid_instruction_rejected(setup):
    c, _, _, _, owner, _, _, _ = setup
    assert submit(c, owner, text="  ").status_code == 422


def test_same_project_cannot_run_two_jobs_at_once(setup):
    c, _, _, _, owner, _, worker, _ = setup
    first = submit(c, owner, key="a").json()["id"]
    second = submit(c, owner, key="b").json()["id"]
    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda _: claim(c, worker).json(), range(2)))
    claimed = [x for x in responses if x is not None]
    assert len(claimed) == 1
    assert claimed[0]["id"] in {first, second}
    other = second if claimed[0]["id"] == first else first
    assert status(c, owner, other).json()["state"] == "queued"
    assert claim(c, worker).json() is None
    active = claimed[0]
    assert c.post(f"/worker/{active['id']}/report", headers=worker, json={
        "claim": active["claim"], "outcome": "succeeded", "summary": "simulated",
        "evidence": [], "verification": "not_verified"
    }).status_code == 200
    assert claim(c, worker).json()["id"] == other


def test_uncertain_job_blocks_same_project_but_not_other_project(setup):
    c, dsn, _, _, owner, _, worker, _ = setup
    job = submit(c, owner, key="a").json()["id"]
    assert claim(c, worker).json()["id"] == job
    with psycopg.connect(dsn) as db:
        db.execute("UPDATE jobs SET lease_until=now()-interval '1 second' WHERE id=%s", (job,))
    pending = submit(c, owner, key="b").json()["id"]
    unrelated = submit(c, owner, key="c", project="p2").json()["id"]
    assert claim(c, worker).json()["id"] == unrelated
    assert status(c, owner, job).json()["state"] == "uncertain"
    assert status(c, owner, pending).json()["state"] == "queued"
    assert claim(c, worker).json() is None


def test_project_history_scoped_and_paginated(setup):
    c, _, _, _, owner, other, worker, _ = setup
    first = submit(c, owner, key="one").json()["id"]
    assert run_once(c,worker)
    second = submit(c, owner, key="two").json()["id"]
    unrelated = submit(c, other, server="s2").json()["id"]
    page = c.get("/jobs",headers=owner,params={"server":"s1","project":"p1","limit":1})
    assert page.status_code == 200
    assert [j["id"] for j in page.json()["jobs"]] == [second]
    assert page.json()["next_cursor"] == second
    rest = c.get("/jobs",headers=owner,params={"server":"s1","project":"p1",
                                                 "limit":1,"before_id":second})
    assert [j["id"] for j in rest.json()["jobs"]] == [first]
    assert rest.json()["next_cursor"] is None
    assert c.get("/jobs",headers=other,params={"server":"s1","project":"p1"}).status_code == 403
    assert c.get("/jobs",headers=owner,params={"server":"s1","project":"p1",
                                                "before_id":unrelated}).status_code == 404
    assert c.get("/jobs",headers=owner,params={"server":"s1","project":"p1","limit":51}).status_code == 422


def test_mcp_protocol_to_postgres_controller_and_simulated_worker(setup):
    import asyncio
    import httpx
    from mcp.shared.memory import create_connected_server_and_client_session
    from bridge.mcp_tools import create_mcp
    c, dsn, projects, grants, owner, other, worker, _ = setup
    app = create_app(dsn,projects,grants)
    transport = httpx.ASGITransport(app=app)
    async def exercise():
        server = create_mcp("http://127.0.0.1:8000",owner["Authorization"][7:],transport=transport)
        async with create_connected_server_and_client_session(server) as client:
            result = await client.call_tool("submit_instruction",{
                "server":"s1","project":"p1","request_key":"mcp-round-trip",
                "instruction":"test service","deadline_seconds":300})
            assert not result.isError
            job = result.structuredContent["id"]
            assert run_once(c,worker)
            result = await client.call_tool("get_report",{"job_id":job})
            assert result.structuredContent["report"]["evidence"] == ["simulated only; no external action"]
        # New MCP client can recover historical job without knowing the old ID.
        async with create_connected_server_and_client_session(server) as fresh:
            history = await fresh.call_tool("list_project_jobs",{"server":"s1","project":"p1"})
            assert history.structuredContent["jobs"][0]["id"] == job
        # Another principal cannot retrieve the report.
        foreign = create_mcp("http://127.0.0.1:8000",other["Authorization"][7:],transport=transport)
        async with create_connected_server_and_client_session(foreign) as unauthorized:
            result = await unauthorized.call_tool("get_report",{"job_id":job})
            assert result.isError
    asyncio.run(exercise())


def test_server_heartbeat_and_scoped_registry(setup):
    c, dsn, _, _, owner, other, worker, worker2 = setup
    assert c.get("/servers",headers=owner).json()["servers"][0]["status"] == "offline"
    assert c.post("/worker/heartbeat",headers=worker).status_code == 200
    visible = c.get("/servers",headers=owner).json()["servers"]
    assert [(s["server"],s["status"]) for s in visible] == [("s1","online")]
    assert c.get("/servers",headers=other).json()["servers"][0]["status"] == "offline"
    assert c.post("/worker/heartbeat",headers=owner).status_code == 403
    with psycopg.connect(dsn) as db:
        db.execute("UPDATE servers SET last_seen=now()-interval '5 minutes' WHERE server='s1'")
    assert c.get("/servers",headers=owner).json()["servers"][0]["status"] == "offline"


def test_disabled_server_revokes_worker_access_and_survives_restart(setup):
    c, dsn, projects, grants, owner, other, worker, worker2 = setup
    job=submit(c,owner,key="running").json()["id"]
    pending=submit(c,owner,key="queued").json()["id"]
    work=claim(c,worker).json()
    assert work["id"]==job
    assert c.post("/servers/s1/disable",headers=other).status_code == 403
    assert c.post("/servers/s1/disable",headers=owner).json()["status"]=="disabled"
    assert status(c,owner,job).json()["state"]=="uncertain"
    assert status(c,owner,pending).json()["state"]=="queued"
    assert c.post("/worker/heartbeat",headers=worker).status_code==403
    assert claim(c,worker).status_code==403
    assert submit(c,owner,key="new").status_code==409
    assert c.post(f"/worker/{job}/heartbeat",headers=worker,json={"claim":work["claim"]}).status_code==403
    assert c.post(f"/worker/{job}/report",headers=worker,json={
        "claim":work["claim"],"outcome":"succeeded","summary":"late",
        "evidence":[],"verification":"not_verified"}).status_code==403
    assert submit(c,other,server="s2").status_code==200
    assert claim(c,worker2).status_code==200
    with TestClient(create_app(dsn,projects,grants)) as fresh:
        assert fresh.get("/servers",headers=owner).json()["servers"][0]["status"]=="disabled"
        assert claim(fresh,worker).status_code==403


def test_partial_project_owner_cannot_disable_whole_server(setup):
    _, dsn, projects, grants, _, _, worker, _ = setup
    token=secrets.token_hex(32)
    grants={**grants,token:Principal("owner",frozenset({("s1","p1")}))}
    with TestClient(create_app(dsn,projects,grants)) as fresh:
        assert fresh.post("/servers/s1/disable",headers={"Authorization":"Bearer "+token}).status_code==403
        assert fresh.post("/worker/heartbeat",headers=worker).status_code==200


def admin_client(setup):
    _, dsn, projects, grants, owner, *_ = setup
    token = secrets.token_hex(32)
    grants = {**grants, token: Principal("owner", grants[owner["Authorization"][7:]].scopes,
                                         enrollment_delegate=owner["Authorization"][7:])}
    return TestClient(create_app(dsn, projects, grants)), grants, {"Authorization":"Bearer "+token}


def test_enrollment_persists_and_delegates_only_to_designated_owner(setup):
    _, dsn, projects, _, owner, other, worker, _ = setup
    c, grants, admin = admin_client(setup)
    payload = {"server":"new-vps","projects":["site","api"]}
    assert c.post("/admin/servers/enroll",headers=owner,json=payload).status_code==403
    assert c.post("/admin/servers/enroll",headers=worker,json=payload).status_code==403
    assert c.post("/admin/servers/enroll",headers=admin,json={"server":"../bad","projects":["site"]}).status_code==422
    result = c.post("/admin/servers/enroll",headers=admin,json=payload)
    assert result.status_code==201
    assert result.headers["cache-control"]=="no-store"
    token=result.json()["worker_token"]
    new_worker={"Authorization":"Bearer "+token}
    assert c.post("/admin/servers/enroll",headers=admin,json=payload).status_code==409
    assert submit(c,other,server="new-vps",project="site").status_code==403
    assert submit(c,owner,server="new-vps",project="site").status_code==200
    assert claim(c,worker).json() is None
    with TestClient(create_app(dsn,projects,grants)) as fresh:
        assert run_once(fresh,new_worker)
        assert fresh.get("/projects",headers=owner).json()[0]=={"server":"new-vps","project":"api"}
        assert fresh.get("/servers",headers=other).json()["servers"][0]["server"]=="s2"
    with psycopg.connect(dsn) as db:
        assert db.execute("SELECT count(*) FROM worker_credentials WHERE token_hash=%s",(token,)).fetchone()[0]==0


def test_rotation_revokes_old_key_quarantines_running_and_requires_explicit_reenable(setup):
    _, dsn, projects, _, owner, other, worker, worker2 = setup
    c, grants, admin=admin_client(setup)
    job=submit(c,owner).json()["id"]
    assert claim(c,worker).json()["id"]==job
    endpoint="/admin/servers/s1/rotate-worker"
    assert c.post(endpoint,headers=owner,json={}).status_code==403
    assert c.post("/admin/servers/s2/rotate-worker",headers=admin,json={}).status_code==403
    r=c.post(endpoint,headers=admin,json={})
    assert r.status_code==200 and r.headers["cache-control"]=="no-store"
    replacement={"Authorization":"Bearer "+r.json()["worker_token"]}
    assert status(c,owner,job).json()["state"]=="uncertain"
    assert claim(c,worker).status_code==403
    assert c.post("/worker/heartbeat",headers=worker2).status_code==200
    assert submit(c,owner,key="next",project="p2").status_code==200
    with TestClient(create_app(dsn,projects,grants)) as fresh:
        assert claim(fresh,worker).status_code==403
        assert run_once(fresh,replacement)
        assert fresh.post("/servers/s1/disable",headers=owner).status_code==200
        assert fresh.post(endpoint,headers=admin,json={}).status_code==409
        r=fresh.post(endpoint,headers=admin,json={"reenable":True})
        assert r.status_code==200
        assert claim(fresh,replacement).status_code==403
        assert claim(fresh,worker).status_code==403
        assert fresh.post("/worker/heartbeat",headers={"Authorization":"Bearer "+r.json()["worker_token"]}).status_code==200
