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
