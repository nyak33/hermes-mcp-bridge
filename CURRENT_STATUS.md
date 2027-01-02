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

## M2 mock run adapter checkpoint
- Implemented explicit project/session binding, durable local admission journal
  and stable idempotency identity, no automatic replay, run/session identity
  checks, safe stop semantics and fail-closed handling of unknown outcomes.
  The adapter rejects all non-mock network transports and never automatically
  approves a pending control.
- Test-first collection failed before the module existed. Subsequent added
  regressions reproduced a lost terminal report after restart and malformed
  gateway status handling; both were fixed.
- Local mocked adapter + probe: **27 passed**; compilation passed.
- GitHub Actions run 53123034311, commit 050e03727c162ec50c3b4607754c66f83df87fdf:
  **39 passed, 1 warning in 1.81s** (12 PostgreSQL integration, 11 capability
  probe, 16 mock run adapter). Evidence:
  https://github.com/nyak33/hermes-mcp-bridge/actions/runs/53123034311
- This is not a live gateway or security acceptance test. The SQLite journal
  is local worker crash-safety state, not a second central database service.
  Actual Hermes credentials, API compatibility, execution permissions,
  controller/worker wiring and real session continuity are unverified.
- Next: installed gateway read-only report, then test authorized non-root
  integration. Local MCP tool interface can be developed independently in
  the meantime. No laptop or VPS access used.

## M3 local MCP checkpoint
- Official Python MCP SDK 1.29.0 pinned; six scoped local tools registered. No
  raw shell, worker identity, approval or sudo tools.
- Added controller project history with bounded cursor pagination and server/
  project authorization, supporting restart/fresh-chat task recovery.
- Initial MCP test collection failed before the module existed. Two protocol
  tests subsequently exposed missing structured output metadata; fixed by
  declaring typed structured output.
- Local tests (mock gateway, capability probe, SDK in-memory protocol):
  **35 passed, 1 warning**; compilation passed.
- GitHub Actions run 53124069249, commit 680faf07248fe8d700847f1999ede9dae4c9364b:
  **49 passed, 2 warnings in 2.93s** (14 PostgreSQL integration, 11 probe,
  16 mock adapter, 8 MCP protocol). This includes an actual SDK protocol
  round-trip through the PostgreSQL controller and simulated worker,
  cross-owner report denial, and history recovery in a fresh SDK session.
  Evidence: https://github.com/nyak33/hermes-mcp-bridge/actions/runs/53124069249
- The two warnings are from dependency/test client behavior, not failed tests.
  This is not the actual ChatGPT client or a live Hermes gateway.
- Next: live gateway capability check and remote OAuth/Streamable HTTP
  integration; see [M3_CONNECTION.md](M3_CONNECTION.md). No public endpoint
  or server changes were made.

## Installed-version compatibility checkpoint
- Reviewed a supplied read-only staging gateway assessment, summarized without
  private infrastructure details in [M2_INTEGRATION.md](M2_INTEGRATION.md).
- Observed release-specific approval/session capability names and finite
  idempotency metadata; normalized the names and added explicit validated
  profile routing without default-profile fallback. No native clarification
  endpoint is assumed for the assessed build.
- Eight new regression tests initially failed, then passed after the probe
  changes. Local non-database tests: 43 passed.
- GitHub Actions run 53124689260, commit eb7df19a98682436a17ba3417a315dac6f62edaa:
  **57 passed, 2 warnings in 2.39s**, success. Evidence:
  https://github.com/nyak33/hermes-mcp-bridge/actions/runs/53124689260
- Gateway is reportedly non-root and loopback-authenticated, but the normal
  operator identity and broad shared-key profile are not acceptable as the
  remote execution boundary. Next gate: authorize and verify a dedicated
  restricted execution target; no live run, profile changes or deployment
  performed by this project. Separate bridge dependency environment.

## M4 disposable deployment package
- Added owner-private no-overwrite configuration bootstrap, distinct owner,
  worker and database credentials, non-root containerized controller, private
  database network, loopback-only host port, health check, simulation worker
  and stdio launcher. See [deploy/README.md](deploy/README.md).
- Local non-database tests: 50 passed; Python compilation and YAML parsing pass.
  Docker unavailable in local execution environment.
- Initial Docker run 53126424481 started healthy containers but failed host
  HTTP connection because the controller used only an internal Docker network.
  Kept the database internal and added a frontend bridge for the controller
  loopback port. The frontend does not enforce outbound egress restrictions.
- Corrected Docker CI run 53126571287 completed successfully: fresh build,
  generated private config, real loopback authorization and simulation,
  complete down/up preserving volume, retrieved persisted report, disposable
  cleanup. Evidence:
  https://github.com/nyak33/hermes-mcp-bridge/actions/runs/53126571287
- Full regression run 53126571290 at commit 7ea6f3cdc21b564de5312c3e2bd6d5cbf785bc11:
  **64 passed, 2 warnings in 2.03s**. Evidence:
  https://github.com/nyak33/hermes-mcp-bridge/actions/runs/53126571290
- Real multi-host enrollment, independent backup/restore, production upgrade/
  rollback, restricted live Hermes worker, remote OAuth and sudo remain
  pending. No VPS or laptop accessed; no actual Hermes run or deployment to
  owner infrastructure. The draft branch remains unmerged.

## Restricted staging feasibility and server revocation checkpoint
- Reviewed supplied feasibility report; current existing profile is not a
  separate OS execution boundary or independently configured authenticated
  staging endpoint. Separate restricted non-root identity/runtime and
  one-time administrator setup are required for the preferred design.
  See [deploy/HERMES_STAGING_BOUNDARY.md](deploy/HERMES_STAGING_BOUNDARY.md).
  No private report details committed and no administrator changes made.
- Added persistent server registry, scoped heartbeat/online/offline state,
  owner-admin full-server-scope disable, denied worker calls/new jobs after
  disable, and uncertainty marking for already active tasks. Disabled state
  survives restart. No automatic re-enable or claim of remote process stop.
  Read-only list_servers added to the MCP interface; disable is not an MCP tool.
- Regression-first CI run 53127208988 reproduced absent server controls:
  2 failed, 64 passed; MCP tool tests also initially reproduced missing registry.
- Corrected GitHub run 53127431479, commit f16721f72332f4f063fc9185f87dc5390129852a:
  **68 passed, 2 warnings in 3.47s**. Docker staging run 53127431625: success.
  Evidence: https://github.com/nyak33/hermes-mcp-bridge/actions/runs/53127431479
  and https://github.com/nyak33/hermes-mcp-bridge/actions/runs/53127431625.
- Dynamic enrollment/credential rotation, actual multi-host connectivity, true
  backup/restore, remote OAuth, live worker and sudo are not yet verified.
  One-time approved admin setup remains a hard prerequisite to live Hermes
  staging. No password request, sudo bypass, live call or VPS changes.


## Dynamic enrollment and worker credential rotation checkpoint
- Added a separate local enrollment administrator credential, one-time
  worker token issuance, durable hashed worker credentials, designated-owner
  dynamic project grants, and transactional revocation/rotation. Ordinary
  MCP owner and worker credentials cannot enroll or rotate. Existing seed
  config cannot reinstate revoked tokens on restart. Rotating active claims
  marks them uncertain; disabled servers require explicit re-enable.
- Test-first run 53129008777: 2 failed, 68 passed. Corrected branch commit
  82113a7db6bf079e506293971e541ead34a53ceb: **70 passed, 2 warnings**
  (3.52s), PostgreSQL/MCP CI run 53129192943; Docker staging smoke run
  53129193042 succeeded. Local non-database tests: 51 passed, 2 warnings.
  Evidence: https://github.com/nyak33/hermes-mcp-bridge/actions/runs/53129192943
  and https://github.com/nyak33/hermes-mcp-bridge/actions/runs/53129193042.
- See [deploy/ENROLLMENT.md](deploy/ENROLLMENT.md). This local simulation
  API is not remote provisioning; no real VPS enrollment, actual Hermes
  action, production credential distribution, OAuth, owner-key rotation,
  backup/restore revocation reconciliation or sudo verified. Draft unmerged.


## 2 January — privilege contract and logical recovery checkpoint
- Reconciled the saved production plan with the verified GitHub baseline.
  Added an offline, disconnected policy reference with exact elapsed 24-hour
  grant expiry, scoped operation and target allowlist, five-minute proposed
  high-risk approval window, exact request + grant binding, and consumed/
  revoked state rejection. No authentication, ledger, execution or atomic
  consumption implemented; normal MCP paths unchanged. See
  [deploy/PRODUCTION_GATES.md](deploy/PRODUCTION_GATES.md).
- Test-first local import failed before the module existed; then 24 policy
  tests passed. Local non-database tests: 75 passed, 2 warnings, 5 subtests.
- Full regression GitHub run 53304678839 at commit
  aef94abb9738c0abf16f12372e06c3d3a36da746: **94 passed, 2 warnings,
  5 subtests passed** in 3.10s.
  https://github.com/nyak33/hermes-mcp-bridge/actions/runs/53304678839
- Docker CI run 53304678889: passed fresh logical dump/restore into a
  newly created disposable database volume, recovered simulated report and
  dynamic project grant, rejected revoked seed/rotated credentials, accepted
  replacement credential and processed another simulated job.
  https://github.com/nyak33/hermes-mcp-bridge/actions/runs/53304678889
- Not production backup protection: historical stale-snapshot revocation
  reconciliation, encrypted offsite storage, live OAuth/OTP, durable
  privilege ledger and live Hermes worker remain open. No VPS, real sudo,
  production data or existing service changes; draft branch unmerged.
