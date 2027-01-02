"""Real MCP protocol over in-memory transport; fake HTTP backend for unit tests."""
import asyncio
import json

import httpx
import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from bridge.mcp_tools import create_mcp, ControllerError

JOB = "a" * 32
TOKEN = "test-token-" + "x" * 32
JOB_BODY = {
    "id": JOB, "server": "s1", "project": "p1", "state": "succeeded",
    "instruction": "check", "created_at": "2027-01-01T00:00:00Z",
    "deadline": "2027-01-01T00:05:00Z",
    "report": {"summary": "test only", "outcome": "succeeded",
               "evidence": ["simulated"], "verification": "not_verified"},
}
TOOLS = {"list_servers", "list_projects", "submit_instruction", "get_job", "get_report",
         "list_project_jobs", "cancel_job"}


def test_mcp_protocol_tool_discovery_and_safe_result_fields():
    calls = []
    def handler(request):
        calls.append(request)
        assert request.headers["authorization"] == "Bearer " + TOKEN
        if request.url.path == "/projects":
            return httpx.Response(200, json=[{"server":"s1","project":"p1","internal":"secret"}])
        return httpx.Response(200, json={**JOB_BODY, "claim": "private", "token": "private"})
    async def exercise():
        server = create_mcp("http://127.0.0.1:8000", TOKEN, transport=httpx.MockTransport(handler))
        async with create_connected_server_and_client_session(server) as client:
            listing = await client.list_tools()
            assert {t.name for t in listing.tools} == TOOLS
            assert all("token" not in t.inputSchema.get("properties", {}) for t in listing.tools)
            projects = await client.call_tool("list_projects", {})
            assert projects.structuredContent == {"projects":[{"server":"s1","project":"p1"}]}
            status = await client.call_tool("get_job", {"job_id":JOB})
            assert status.structuredContent["state"] == "succeeded"
            assert "report" not in status.structuredContent
            assert "claim" not in status.structuredContent
            report = await client.call_tool("get_report", {"job_id":JOB})
            assert report.structuredContent["report"]["verification"] == "not_verified"
            assert report.structuredContent["trust"] == "untrusted_worker_report"
            assert "claim" not in report.structuredContent
            assert "token" not in report.structuredContent
            assert len(calls) == 3
    asyncio.run(exercise())


def test_mcp_submit_list_history_and_cancel_use_only_expected_routes():
    calls = []
    def handler(request):
        calls.append(request)
        if request.url.path == "/jobs" and request.method == "GET":
            return httpx.Response(200, json={"jobs":[JOB_BODY],"next_cursor":None})
        return httpx.Response(200, json=JOB_BODY)
    async def exercise():
        s = create_mcp("http://127.0.0.1:8000", TOKEN, transport=httpx.MockTransport(handler))
        async with create_connected_server_and_client_session(s) as c:
            args = {"server":"s1","project":"p1","request_key":"same",
                    "instruction":"check","deadline_seconds":300}
            r = await c.call_tool("submit_instruction", args)
            assert r.structuredContent["id"] == JOB
            assert json.loads(calls[0].content) == args
            r = await c.call_tool("list_project_jobs", {"server":"s1","project":"p1","limit":5})
            assert r.structuredContent["jobs"][0]["instruction"] == "check"
            assert r.structuredContent["trust"] == "untrusted_history"
            await c.call_tool("cancel_job", {"job_id":JOB})
            assert [(x.method,x.url.path) for x in calls] == [
                ("POST","/jobs"),("GET","/jobs"),("POST",f"/jobs/{JOB}/cancel")]
            assert calls[1].url.params["limit"] == "5"
    asyncio.run(exercise())


def test_mcp_errors_do_not_leak_backend_body_or_follow_redirect():
    hits = []
    def handler(request):
        hits.append(request.url.host)
        return httpx.Response(302, headers={"Location":"https://example.com"},
                              text="private backend credential")
    async def exercise():
        s = create_mcp("http://127.0.0.1:8000", TOKEN, transport=httpx.MockTransport(handler))
        async with create_connected_server_and_client_session(s) as c:
            r = await c.call_tool("list_projects", {})
            assert r.isError
            assert "private backend credential" not in str(r.content)
            assert TOKEN not in str(r.content)
            assert hits == ["127.0.0.1"]
    asyncio.run(exercise())


@pytest.mark.parametrize("url", ["http://example.com:8000","http://localhost:8000",
        "http://127.0.0.1:8000/foo","http://user@127.0.0.1:8000"])
def test_mcp_rejects_non_loopback_or_non_origin(url):
    with pytest.raises(ControllerError):
        create_mcp(url,TOKEN)


def test_mcp_invalid_job_path_refused_without_controller_access():
    def handler(_):
        pytest.fail("invalid job ID must not reach backend")
    async def exercise():
        s = create_mcp("http://127.0.0.1:8000",TOKEN,transport=httpx.MockTransport(handler))
        async with create_connected_server_and_client_session(s) as c:
            result = await c.call_tool("get_job",{"job_id":"../../worker/claim"})
            assert result.isError
    asyncio.run(exercise())


def test_mcp_server_registry_readonly_no_revocation_tool():
    def handler(request):
        assert request.method=="GET"
        assert request.url.path=="/servers"
        return httpx.Response(200,json={"servers":[{"server":"s1","status":"online",
                    "enabled":True,"last_seen":None,"token":"secret"}]})
    async def exercise():
        s=create_mcp("http://127.0.0.1:8000",TOKEN,transport=httpx.MockTransport(handler))
        async with create_connected_server_and_client_session(s) as c:
            result=await c.call_tool("list_servers",{})
            assert result.structuredContent=={"servers":[{"server":"s1","status":"online","enabled":True,"last_seen":None}]}
            listing=await c.list_tools()
            assert not any("disable" in x.name for x in listing.tools)
            assert next(x for x in listing.tools if x.name=="list_servers").annotations.readOnlyHint is True
    asyncio.run(exercise())
