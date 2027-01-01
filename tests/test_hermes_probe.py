import httpx
import pytest

from bridge.hermes_probe import probe, ProbeError


CAPS = {
    "object": "hermes.api_server.capabilities",
    "platform": "hermes-agent",
    "auth": {"type": "bearer", "required": True},
    "features": {
        "run_submission": True, "run_status": True, "run_stop": True,
        "run_approval": True, "run_cancel": False,
        "session_list": True,
    },
}


def test_readonly_capability_check_uses_local_bearer_and_no_content():
    def handler(request):
        assert request.method == "GET"
        assert request.url.path == "/v1/capabilities"
        assert request.headers["authorization"] == "Bearer fake-test-secret"
        assert not request.content
        return httpx.Response(200, json={**CAPS, "other": "do not expose"})
    result = probe("http://127.0.0.1:8642", "fake-test-secret",
                   transport=httpx.MockTransport(handler))
    assert result == {
        "authenticated": True, "run_api_advertised": True,
        "features": {
            "run_submission": True, "run_status": True,
            "run_events_sse": False, "run_stop": True, "run_cancel": False,
            "run_approval": True, "run_unknown_resolution": False,
            "session_list": True, "approval_events": False,
            "session_resources": False, "run_clarification": False,
        },
        "idempotency":{"supported":False,"durable":False,"retention_seconds":None},
    }


@pytest.mark.parametrize("url", [
    "https://example.com", "http://0.0.0.0:8642",
    "http://localhost:8642", "http://127.0.0.1:8642/other",
    "http://secret@127.0.0.1:8642", "http://127.0.0.1:8642?secret=x",
])
def test_non_strict_loopback_urls_rejected(url):
    def no_request(request):
        pytest.fail("must reject before sending token")
    with pytest.raises(ProbeError):
        probe(url, "fake-test-secret", transport=httpx.MockTransport(no_request))


def test_redirect_never_followed():
    calls = []
    def redirect(request):
        calls.append(request.url.host)
        return httpx.Response(302, headers={"Location": "https://example.com/"})
    with pytest.raises(ProbeError):
        probe("http://127.0.0.1:8642", "fake-test-secret",
              transport=httpx.MockTransport(redirect))
    assert calls == ["127.0.0.1"]


def test_requires_auth_and_recognized_capabilities():
    for body in (
        {**CAPS, "auth": {"type": "bearer", "required": False}},
        {**CAPS, "object": "unknown"},
        {**CAPS, "features": []},
    ):
        with pytest.raises(ProbeError):
            probe("http://127.0.0.1:8642", "fake-test-secret",
                  transport=httpx.MockTransport(lambda request: httpx.Response(200, json=body)))


def test_partial_api_does_not_claim_run_support():
    result = probe("http://127.0.0.1:8642", "fake-test-secret",
                   transport=httpx.MockTransport(lambda request: httpx.Response(
                       200, json={**CAPS, "features": {"run_submission": True, "run_status": "true"}}
                   )))
    assert result["run_api_advertised"] is False
    assert result["features"]["run_status"] is False


def test_errors_never_include_gateway_body_or_secret():
    with pytest.raises(ProbeError) as exc:
        probe("http://127.0.0.1:8642", "fake-test-secret",
              transport=httpx.MockTransport(lambda request: httpx.Response(401, text="secret payload")))
    assert "secret" not in str(exc.value)


def test_installed_release_aliases_and_idempotency_metadata():
    body = {**CAPS, "features": {
        "run_submission": True, "run_status": True, "run_stop": True,
        "run_approval_response": True, "approval_events": True,
        "session_resources": True, "session_chat": True,
        "runs_idempotency": {"supported": True, "durable": True,"retention_seconds":86400},
    }}
    result = probe("http://127.0.0.1:8642","fake-test-secret",
                   transport=httpx.MockTransport(lambda _: httpx.Response(200,json=body)))
    assert result["features"]["run_approval"] is True
    assert result["features"]["session_list"] is True
    assert result["features"]["approval_events"] is True
    assert result["features"]["run_clarification"] is False
    assert result["idempotency"] == {"supported":True,"durable":True,"retention_seconds":86400}


def test_named_profile_route_explicit_no_default_fallback():
    paths=[]
    def handler(request):
        paths.append(request.url.path)
        return httpx.Response(401)
    with pytest.raises(ProbeError):
        probe("http://127.0.0.1:8642","fake-test-secret",profile="bridge-test",
              transport=httpx.MockTransport(handler))
    assert paths == ["/p/bridge-test/v1/capabilities"]


@pytest.mark.parametrize("profile", ["../default", "a/b", "%2fdefault", "a?x=y", ""])
def test_profile_route_validation_rejects_injection(profile):
    with pytest.raises(ProbeError):
        probe("http://127.0.0.1:8642","fake-test-secret",profile=profile,
              transport=httpx.MockTransport(lambda _: pytest.fail("invalid profile sent")))


def test_idempotency_not_assumed_for_malformed_flags():
    body={**CAPS,"features":{**CAPS["features"],"runs_idempotency":{
        "supported":"true","durable":True,"retention_seconds":True}}}
    result=probe("http://127.0.0.1:8642","fake-test-secret",
                 transport=httpx.MockTransport(lambda _:httpx.Response(200,json=body)))
    assert result["idempotency"] == {"supported":False,"durable":False,"retention_seconds":None}
