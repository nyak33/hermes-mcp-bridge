# Current status — M1 prototype

## Checkpoint
M0 complete. M1 core simulation verified in CI; draft review and remaining milestone checks pending. Draft implementation: PostgreSQL-backed job
registry and queue, scoped owner/worker API, transactional claim, idempotency,
lease/deadline handling, cancellation, simulation reports and ten integration
tests. Project registration and grants are explicit startup configuration;
server enrollment/revocation UI, OAuth, MCP, actual Hermes and sudo are later.

## Verification evidence
- Initial test-first run failed at collection because the implementation module
  did not exist.
- All 10 integration tests collected after implementation.
- Python compilation passed.
- Actual PostgreSQL test run blocked in setup: the execution environment denies
  AF_UNIX sockets (PermissionError). No database integration test could run locally.
- GitHub Actions run 53121757794, job 164498390252, commit 13e1b496ecb7d2fa3e7ac92716dc8421228bd399: PostgreSQL 16.16 service, **10 passed, 1 warning in 1.46s**; job conclusion success.
- Evidence: https://github.com/nyak33/hermes-mcp-bridge/actions/runs/53121757794
- The local socket limitation did not affect CI. The warning was a Starlette/httpx test-client deprecation; GitHub also warned about the Node runtime of the workflow actions. Neither blocked the test run.

## Risks and limits
No deployment, real server credentials, shell execution or privileged action.
The simulator only demonstrates the proposed flow. Static grants are adequate
for local simulation, not a production identity system. No claims of production security. The core loop has CI evidence; review, a fresh-start operational demo and milestone acceptance remain pending.

## Next
Review the draft PR and finish M1's operational demo/acceptance checks before merging. For M2, inspect the actual Hermes version and API capabilities in an authorized test environment. No laptop/VPS access was used.

## M1 review and M2 preflight update
- Identified and reproduced two project safety gaps: concurrent admissions within one project and new admissions after uncertain execution. GitHub CI run 53122047829: 2 failed (the added regressions), 10 passed.
- Added project-row transactional admission locking and fail-closed project quarantine after uncertainty. Other projects can continue; reconciliation to clear quarantine remains a future gated operation.
- Added a strictly loopback, read-only Hermes capability probe. Mock HTTP transport tests: 11 passed locally; no real gateway call made. Capabilities advertised by Hermes are not proof of security enforcement.
- GitHub Actions run 53122209305, commit e27d64cfe78a6939755d30e2558ce05f4363b578, PostgreSQL 16.16: **23 passed, 1 warning in 1.59s**. This covers 12 database integration tests and 11 probe tests.
- CI evidence: https://github.com/nyak33/hermes-mcp-bridge/actions/runs/53122209305
- Live M2 prerequisites: see [M2_INTEGRATION.md](M2_INTEGRATION.md). Await read-only installed gateway capability report. No SSH, real Hermes API, live execution or sudo was used.
