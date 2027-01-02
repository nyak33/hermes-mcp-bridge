"""Read-only M2 gateway capability probe; never submit work or expose raw responses."""
import argparse
import json
import os
import re
from urllib.parse import urlsplit

import httpx


FEATURES = (
    "run_submission", "run_status", "run_events_sse", "run_stop", "run_cancel",
    "run_approval", "run_unknown_resolution", "session_list",
    "approval_events", "session_resources", "run_clarification",
)


class ProbeError(RuntimeError):
    """A safe, sanitized gateway probe failure."""


def probe(base_url: str, token: str, *, profile: str | None = None, transport=None) -> dict:
    try:
        url = urlsplit(base_url)
        port = url.port
        if (url.scheme not in ("http", "https")
                or url.hostname not in ("127.0.0.1", "::1")
                or url.username is not None or url.password is not None
                or url.path not in ("", "/") or url.query or url.fragment
                or port is None or not 1 <= port <= 65535):
            raise ValueError
    except ValueError:
        raise ProbeError("Explicit literal loopback URL and port required") from None
    if (not token or len(token) > 4096 or
            any(not 33 <= ord(c) <= 126 for c in token)):
        raise ProbeError("Invalid local API credential format")
    if profile is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", profile):
        raise ProbeError("Invalid explicit profile name")
    path = "/v1/capabilities" if profile is None else f"/p/{profile}/v1/capabilities"
    try:
        with httpx.Client(
            base_url=base_url, headers={"Authorization": f"Bearer {token}"},
            timeout=5.0, follow_redirects=False, trust_env=False, transport=transport,
        ) as client:
            with client.stream("GET", path) as response:
                if response.status_code != 200:
                    raise ProbeError(f"Gateway capability check failed (HTTP {response.status_code})")
                raw = bytearray()
                for chunk in response.iter_bytes():
                    if len(raw) + len(chunk) > 65536:
                        raise ProbeError("Gateway capability response too large")
                    raw.extend(chunk)
        body = json.loads(raw)
    except (httpx.HTTPError, ValueError, UnicodeError):
        raise ProbeError("Gateway capability check unavailable or invalid") from None
    if not isinstance(body, dict) or body.get("object") != "hermes.api_server.capabilities":
        raise ProbeError("Unrecognized gateway capability contract")
    auth, features = body.get("auth"), body.get("features")
    if not isinstance(auth, dict) or auth.get("type") != "bearer" or auth.get("required") is not True:
        raise ProbeError("Gateway does not advertise required bearer authentication")
    if not isinstance(features, dict):
        raise ProbeError("Gateway capability features missing or invalid")
    flags = {name: features.get(name) is True for name in FEATURES}
    # Capability names vary across releases. Normalize only explicit true flags.
    flags["run_approval"] |= features.get("run_approval_response") is True
    flags["session_list"] |= features.get("session_resources") is True
    flags["run_clarification"] |= features.get("run_clarify") is True
    raw_idempotency = features.get("runs_idempotency")
    if not isinstance(raw_idempotency, dict):
        raw_idempotency = {}
    retention = raw_idempotency.get("retention_seconds")
    supported = raw_idempotency.get("supported") is True
    valid_retention = supported and type(retention) is int and retention > 0
    return {
        "authenticated": True,
        "run_api_advertised": all(flags[k] for k in ("run_submission", "run_status", "run_stop")),
        "features": flags,
        "idempotency": {
            "supported": supported,
            "durable": supported and raw_idempotency.get("durable") is True,
            "retention_seconds": retention if valid_retention else None,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only local Hermes capability check")
    parser.add_argument("--url", required=True, help="Literal loopback URL with explicit port")
    parser.add_argument("--profile", help="Explicit local profile; no fallback on failure")
    args = parser.parse_args()
    try:
        print(json.dumps(probe(args.url, os.environ.get("HERMES_API_KEY", ""), profile=args.profile), indent=2))
    except ProbeError as exc:
        parser.exit(1, f"Probe blocked: {exc}\n")


if __name__ == "__main__":
    main()
