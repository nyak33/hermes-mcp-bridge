# Technical Direction — proposed MVP
Version: 0.2 | Status: Python-first direction agreed; validate in prototype | 2027-01-01

The product requirements in [PRD.md](PRD.md) take precedence. This document describes replaceable technical choices, not implementation code or a fixed schema.

| Layer | Recommended choice | Rationale |
|---|---|---|
| Core language | Python 3.12+ (supported pinned version) | One language across controller, MCP and server worker; familiar ecosystem |
| Controller API | FastAPI + Pydantic | Typed validation, lightweight HTTP service |
| MCP | Official MCP Python SDK, Streamable HTTP | Avoid developing the protocol from scratch; pin a client-compatible release |
| Hermes adapter | Existing local Hermes gateway/API via HTTPX or supported gateway protocol | Reuse native execution, sessions and approvals; probe installed capabilities before choosing endpoints |
| Database and queue | PostgreSQL | Durable jobs, reports, approval history and transactional coordination in one service |
| Persistence tooling | SQLAlchemy + Alembic | Explicit migrations and testable persistence layer |
| Server worker | Lightweight Python process managed by systemd on Linux | Outbound polling/heartbeat, restart recovery, no inbound worker API |
| Central deployment | Docker Compose on an existing compatible host | Reproducible service and database deployment |
| Edge and authentication | Cloudflare Tunnel/Zero Trust + MCP-compatible OAuth and application authorization | Protect origin, authenticate users, enforce independent server/project scopes |
| Privilege control | OS isolation plus separate restricted privileged helper | Non-root by default; owner-authorized, bounded operations only; prototype before enabling |
| Packaging and verification | uv, pytest, Ruff, GitHub Actions | Locked dependencies, reproducible tests and release checks |
| User interface | ChatGPT; minimal authenticated approval page only if needed | No dashboard in MVP |

## Architecture direction
One central controller and database; one lightweight worker per enrolled server. The controller exposes MCP tools and a separate authenticated worker interface. A worker pulls its assigned jobs, delegates to local Hermes, then posts normalized progress and reports. Durable job state supports leases, deduplication, cancellation, reconciliation of uncertain results and per-project isolation. Report evidence cannot authorize new actions.

Use PostgreSQL transactional job claiming initially instead of adding another queue system. No Redis, Celery, Kafka, Kubernetes, React or separate AI model unless a measured need emerges. SQL and limited shell tooling supplement Python. Python is the sole general-purpose implementation language for the controller, worker and supporting services. Rust is out of scope; do not add a second language or toolchain without an explicit new decision.

## Alternatives
- Node.js/TypeScript: good MCP ecosystem, especially if a rich web UI becomes essential; adds no decisive benefit for the current Python-oriented worker.
- Go and Rust: not selected; a second language and toolchain would add unnecessary development, build and maintenance complexity for this project.
- SQLite: suitable for isolated local tests, but PostgreSQL is the proposed shared production state store.
- Managed database: acceptable if operations cost, data residency and backup requirements justify it; not mandatory.

## Integration and release checks
Confirm actual Hermes version, API/session/approval capabilities and local execution isolation; confirm the actual ChatGPT MCP client's OAuth/tool support, including whether an independently authenticated in-chat approval is available. Use a secure approval page otherwise. Validate Cloudflare configuration, credential separation and revocation, and recovery from database/worker restarts. Choose pinned compatible package versions after the baseline probe. Evaluate reusable open-source components before implementing; audit licenses, maintenance and security and preserve required attribution. Do not copy unverified code.

## Reference documentation
- MCP Python SDK: https://github.com/modelcontextprotocol/python-sdk
- FastAPI: https://fastapi.tiangolo.com/
- Hermes upstream integration: https://github.com/NousResearch/hermes-agent
- PostgreSQL locking: https://www.postgresql.org/docs/current/sql-select.html
- Cloudflare Tunnel: https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/

No actual application code, credentials, internal host details or deployment configuration is included in this planning document.
