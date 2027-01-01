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
