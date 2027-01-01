# Current status — M1 prototype

## Checkpoint
M0 complete. M1 in progress. Draft implementation: PostgreSQL-backed job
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
  AF_UNIX sockets (PermissionError). No database integration test has passed yet.
- GitHub CI is intended to run the same tests using a disposable PostgreSQL
  service; require actual results before accepting M1.

## Risks and limits
No deployment, real server credentials, shell execution or privileged action.
The simulator only demonstrates the proposed flow. Static grants are adequate
for local simulation, not a production identity system. No claims of completed
M1 or production security until integration verification and review.

## Next
Run the PostgreSQL integration suite in CI or an authorized test environment,
fix any failures and review the diff before merging. Then proceed to M2 after
the actual Hermes version and API capabilities have been checked.
