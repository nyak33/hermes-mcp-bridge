"""Read-only M2 gateway capability probe; never submit work or expose raw responses."""
import argparse
import json
import os
from urllib.parse import urlsplit

import httpx


FEATURES = (
    "run_submission", "run_status", "run_events_sse", "run_stop", "run_cancel",
    "run_approval", "run_unknown_resolution", "session_list",
)


class ProbeError(RuntimeError):
    """A safe, sanitized gateway probe failure."""


def probe(base_url: str, token: str, *, transport=None) -> dict:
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
    try:
        with httpx.Client(
            base_url=base_url, headers={"Authorization": f"Bearer {token}"},
            timeout=5.0, follow_redirects=False, trust_env=False, transport=transport,
        ) as client:
            with client.stream("GET", "/v1/capabilities") as response:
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
    return {
        "authenticated": True,
        "run_api_advertised": all(flags[k] for k in ("run_submission", "run_status", "run_stop")),
        "features": flags,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only local Hermes capability check")
    parser.add_argument("--url", required=True, help="Literal loopback URL with explicit port")
    args = parser.parse_args()
    try:
        print(json.dumps(probe(args.url, os.environ.get("HERMES_API_KEY", "")), indent=2))
    except ProbeError as exc:
        parser.exit(1, f"Probe blocked: {exc}\n")


if __name__ == "__main__":
    main()
