# Hermes MCP Bridge

Planning baseline: [PRD](PRD.md), [architecture](ARCHITECTURE.md),
[tech stack](TECH_STACK.md), [roadmap](ROADMAP.md).

## M1 prototype (not production)

The FastAPI factory `bridge.api.create_app` accepts an explicit PostgreSQL
DSN, server/project registry and scoped credentials. The simulated worker
does not evaluate instructions, invoke a shell, contact Hermes or use sudo.
A simulated success is distinct from verification of an actual operation.

The integration suite exercises the API against disposable PostgreSQL with
a unique temporary schema per test.

### Reproduce

Python 3.12 and uv:

```sh
uv sync --group local-postgres
uv run python -m pytest -q
```

Alternatively use a dedicated disposable test database (never production):

```sh
uv sync
BRIDGE_TEST_DSN='postgresql://user:password@localhost:5432/test_db' uv run python -m pytest -q
```

The test user needs permission to create/drop its test schemas. The optional
local PostgreSQL group starts a temporary PostgreSQL process and requires local
socket access. The GitHub Actions workflow uses a disposable PostgreSQL service.

No network-facing deployment or real server access is supported yet. Owner and
worker grants are explicit startup configuration, not a production OAuth
implementation. No credentials are stored in the repo; CI uses disposable
test-only values.

See [CURRENT_STATUS.md](CURRENT_STATUS.md) for verification and limitations.

## M2 capability preflight (read-only)

The new `bridge.hermes_probe` module checks the installed gateway's advertised
capabilities through its authenticated local API. It accepts only literal
loopback origins and never starts a run, calls sudo, forwards a credential,
or returns raw gateway response contents. Use an authorized local environment
where the existing API credential is already available as an environment
variable; do not paste or commit its value.

```sh
uv run python -m bridge.hermes_probe --url http://127.0.0.1:8642
```

A positive response is only an advertised API capability check. It does not
prove that workspace isolation, session routing, approval enforcement, or
non-root execution is safe. No real Hermes integration is enabled.

The controller serializes jobs per project. A project with an uncertain
previous execution remains blocked pending reconciliation; other authorized
projects can continue. A real reconciliation/approval flow is not enabled in
this local prototype.

## M3 local MCP tool interface

The official MCP Python SDK 1.29 is pinned for the current prototype. Seven
tools are registered: list_servers, list_projects, submit_instruction, get_job, get_report,
list_project_jobs and cancel_job. They use the controller's existing scoped
owner API. The history endpoint has a bounded cursor and the report tool
labels worker output untrusted. No worker lease token, raw terminal,
approval or sudo tool is exposed.

For local stdio only, provide an authorized loopback controller URL in
BRIDGE_CONTROLLER_URL and a scoped credential in BRIDGE_OWNER_TOKEN.
Launch the process as:

```sh
uv run python -m bridge.mcp_tools
```

This is not a public MCP endpoint or an OAuth implementation. Do not share
this single-owner stdio server between users or expose it through a tunnel.
MCP SDK/client compatibility, remote OAuth and per-request identity mapping
must be verified separately before enabling the real ChatGPT connection.

The protocol tests use the SDK's connected in-memory client and server;
the PostgreSQL round-trip test also exercises the actual controller and
simulated worker. No actual Hermes dispatch is enabled.

## Server heartbeat and disable
Workers update their enrolled server heartbeat during claims, progress and
reports, or through the idle heartbeat endpoint. Owners see scoped server
status; after 120 seconds without successful contact the server is offline.
An owner covering all registered projects on that server can disable it via
the controller's separate administrative API. Disabled servers cannot claim,
report, heartbeat or receive new jobs; in-flight jobs become uncertain and
queued jobs remain blocked until expiry or explicit cancellation. Disabling
does not stop a remote process already running. The status persists through
controller restart. Re-enrollment/token rotation and reconciliation are
separate future operations; no automatic re-enable.
