import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from bridge.hermes_runs import HermesRunAdapter, RunBlocked, RunUncertain


BINDINGS = {("s1", "alpha"): "session_alpha", ("s1", "beta"): "session_beta"}


def adapter(tmp_path, handler, bindings=BINDINGS):
    return HermesRunAdapter(tmp_path / "private" / "journal.sqlite", bindings,
                            httpx.MockTransport(handler))


def accepted(run="run_123"):
    return httpx.Response(202, json={"run_id": run, "status": "started"})


def test_submit_persists_run_and_does_not_resubmit_after_restart(tmp_path):
    calls = []
    def handle(request):
        calls.append(request)
        assert request.method == "POST"
        assert request.url.path == "/v1/runs"
        assert json.loads(request.content) == {"input": "check service", "session_id": "session_alpha"}
        assert request.headers["Idempotency-Key"]
        return accepted()
    first = adapter(tmp_path, handle)
    assert first.submit("job_a", "s1", "alpha", "check service") == "run_123"
    restarted = adapter(tmp_path, handle)
    assert restarted.submit("job_a", "s1", "alpha", "check service") == "run_123"
    assert len(calls) == 1
    assert (tmp_path / "private" / "journal.sqlite").stat().st_mode & 0o777 == 0o600


def test_changed_instruction_or_project_cannot_reuse_job(tmp_path):
    a = adapter(tmp_path, lambda _: accepted())
    a.submit("job_a", "s1", "alpha", "first")
    with pytest.raises(RunBlocked):
        a.submit("job_a", "s1", "alpha", "changed")
    with pytest.raises(RunBlocked):
        a.submit("job_a", "s1", "beta", "first")


def test_unknown_project_and_duplicate_session_bindings_refused(tmp_path):
    def handler(_):
        pytest.fail("must not contact gateway")
    a = adapter(tmp_path, handler)
    with pytest.raises(RunBlocked):
        a.submit("job_a", "s2", "alpha", "test")
    with pytest.raises(RunBlocked):
        adapter(tmp_path, handler, {("s1", "a"): "same", ("s1", "b"): "same"})


def test_no_real_transport_enabled(tmp_path):
    with pytest.raises(RunBlocked):
        HermesRunAdapter(tmp_path / "journal.sqlite", BINDINGS, httpx.HTTPTransport())


def test_ambiguous_submission_never_retries_even_after_restart(tmp_path):
    calls = []
    def timeout(request):
        calls.append(request)
        raise httpx.ReadTimeout("fake endpoint detail")
    a = adapter(tmp_path, timeout)
    with pytest.raises(RunUncertain):
        a.submit("job_a", "s1", "alpha", "test")
    restarted = adapter(tmp_path, timeout)
    with pytest.raises(RunUncertain):
        restarted.submit("job_a", "s1", "alpha", "test")
    with pytest.raises(RunBlocked):
        restarted.submit("job_b", "s1", "alpha", "other task")
    assert len(calls) == 1


def test_concurrent_submissions_only_one_admission(tmp_path):
    calls = []
    def handle(request):
        calls.append(request)
        return accepted()
    a = adapter(tmp_path, handle)
    def attempt(job):
        try:
            return a.submit(job, "s1", "alpha", "test")
        except (RunBlocked, RunUncertain):
            return None
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(attempt, ["job_a", "job_b"]))
    assert results.count("run_123") == 1
    assert len(calls) == 1


def test_status_requires_matching_run_and_session(tmp_path):
    def handle(request):
        if request.method == "POST":
            return accepted()
        return httpx.Response(200, json={"run_id": "run_123", "session_id": "wrong",
                                         "status": "completed", "output": "not our job"})
    a = adapter(tmp_path, handle)
    a.submit("job_a", "s1", "alpha", "test")
    with pytest.raises(RunUncertain):
        a.status("job_a")
    with pytest.raises(RunBlocked):
        a.submit("job_b", "s1", "alpha", "other")


def test_stop_is_not_cancellation_and_terminal_is_not_verified(tmp_path):
    calls = []
    def handle(request):
        calls.append((request.method, request.url.path))
        if request.url.path == "/v1/runs":
            return accepted("run_456" if calls.count(("POST", "/v1/runs")) > 1 else "run_123")
        if request.url.path.endswith("/stop"):
            return httpx.Response(200, json={"status": "stopping"})
        state = "cancelled" if calls.count(("GET", "/v1/runs/run_123")) > 1 else "running"
        return httpx.Response(200, json={"run_id": "run_123", "session_id": "session_alpha",
                                         "status": state, "output": "report"})
    a = adapter(tmp_path, handle)
    a.submit("job_a", "s1", "alpha", "test")
    assert a.stop("job_a") == "stopping"
    assert a.status("job_a")["state"] == "cancelled"
    assert a.submit("job_b", "s1", "alpha", "next") == "run_456"


def test_approval_wait_never_auto_responds(tmp_path):
    calls = []
    def handle(request):
        calls.append((request.method, request.url.path))
        if request.method == "POST":
            return accepted()
        return httpx.Response(200, json={"run_id": "run_123", "session_id": "session_alpha",
                        "status": "waiting_for_approval", "pending_controls": [{"secret": "not exposed"}]})
    a = adapter(tmp_path, handle)
    a.submit("job_a", "s1", "alpha", "test")
    result = a.status("job_a")
    assert result["state"] == "waiting_for_approval"
    assert result["verification"] == "not_verified"
    assert "pending_controls" not in result
    assert calls == [("POST", "/v1/runs"), ("GET", "/v1/runs/run_123")]


def test_completed_output_is_unverified_and_next_project_job_allowed(tmp_path):
    submissions = []
    def handle(request):
        if request.method == "POST":
            submissions.append(request)
            return accepted("run_456" if len(submissions) > 1 else "run_123")
        return httpx.Response(200, json={"run_id": "run_123", "session_id": "session_alpha",
                                         "status": "completed", "output": "done"})
    a = adapter(tmp_path, handle)
    a.submit("job_a", "s1", "alpha", "test")
    assert a.status("job_a") == {"state": "executed", "untrusted_output": "done",
                                 "verification": "not_verified"}
    assert a.submit("job_b", "s1", "alpha", "next") == "run_456"


@pytest.mark.parametrize("status", ["unknown", "interrupted", "new_status"])
def test_unrecognized_or_interrupted_state_quarantines_project(tmp_path, status):
    def handle(request):
        if request.method == "POST":
            return accepted()
        return httpx.Response(200, json={"run_id": "run_123", "session_id": "session_alpha",
                                         "status": status})
    a = adapter(tmp_path, handle)
    a.submit("job_a", "s1", "alpha", "test")
    assert a.status("job_a")["state"] == "uncertain"
    with pytest.raises(RunBlocked):
        a.submit("job_b", "s1", "alpha", "next")


def test_duplicate_gateway_run_id_is_uncertain(tmp_path):
    a = adapter(tmp_path, lambda _: accepted())
    a.submit("job_a", "s1", "alpha", "one")
    with pytest.raises(RunUncertain):
        a.submit("job_b", "s1", "beta", "two")


def test_terminal_report_can_be_retrieved_after_adapter_restart(tmp_path):
    def handle(request):
        if request.method == "POST":
            return accepted()
        return httpx.Response(200, json={"run_id":"run_123","session_id":"session_alpha",
                                        "status":"completed","output":"test evidence"})
    a = adapter(tmp_path, handle)
    a.submit("job_a","s1","alpha","test")
    assert a.status("job_a")["untrusted_output"] == "test evidence"
    assert adapter(tmp_path,handle).status("job_a")["untrusted_output"] == "test evidence"


def test_malformed_gateway_status_is_uncertain(tmp_path):
    def handle(request):
        if request.method == "POST":
            return accepted()
        return httpx.Response(200,json={"run_id":"run_123","session_id":"session_alpha",
                                        "status":{"unexpected":"shape"}})
    a = adapter(tmp_path,handle)
    a.submit("job_a","s1","alpha","test")
    assert a.status("job_a")["state"] == "uncertain"
