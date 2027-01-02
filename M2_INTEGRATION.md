# M2 integration checkpoints
Status: preflight and mock-only run adapter implemented; no live Hermes run enabled.

## Live capability evidence required
- Installed Hermes version and gateway interface; local-only bind and authenticated requests.
- Actual execution identity, workspace boundary and existing session behavior.
- Capability flags for asynchronous runs, status, cancellation/stop and approval/clarification. Advertisement is not proof of enforcement.
- Verify unauthenticated access is denied and credentials stay local. Never collect or paste API keys into a chat, report or repository.

## Adapter contract
Use the documented Hermes gateway API where the installed version supports it. A local worker owns the Hermes credential, never the central controller. Maintain separate, explicitly authorized session bindings per server/project. Missing or changed binding must block until reviewed. Do not use an existing personal conversation as a shared project session by default.

For an admitted job, persist a local execution record and stable job-specific idempotency identity before sending a run request. Persist the returned run identifier; reconcile status after a crash, transport timeout or stop request. Do not retry a submission with uncertain admission unless installed API idempotency behavior has been proven and the original identity/payload are identical.

Map terminal results to an execution outcome, not independent verification. Unknown, interrupted or missing run status after admission requires reconciliation; same-project work remains blocked. A stop request is not proof the run stopped. Do not automatically approve any tool, sudo request, clarification or trust gate. A pending privileged action must be blocked until the separately enforced human authorization path has been implemented and tested.

## Staging acceptance
1. Read-only capability probe; verify no credential/log exposure.
2. Establish dedicated non-root test workspace and authorized session, separate from sensitive existing sessions.
3. Submit harmless test instruction; record job-to-run/session mapping; retrieve the result and verify an expected test artifact independently.
4. Resume same project session; demonstrate unrelated projects cannot share state or execution permissions.
5. Test connection loss, duplicate submission behavior, cancellation, waiting controls and uncertainty. No automatic replay of a side effect.
6. Only after the above, enable the actual worker integration. Preserve emergency manual access and the existing Hermes service.

## Upstream reference
- https://github.com/NousResearch/hermes-agent/blob/main/apps/docs/content/en/user-guide/features/api-server.md
- Upstream currently documents /v1/capabilities and /v1/runs, status and stop controls. Version-specific availability and policy behavior must be tested on the installed system. Do not assume the current upstream API matches existing deployments.

No real server information, secret or configuration is included.

## Mock implementation checkpoint
`bridge/hermes_runs.py` implements the proposed request/status/stop contract with
a mandatory simulated HTTP transport. A real network transport is explicitly
rejected. It requires distinct explicit session bindings and persists a
job-specific admission identity before dispatch in an owner-private local
SQLite file (Python standard library, no additional database service). The
central database remains PostgreSQL. The local journal stores only identifiers,
state and a payload hash, not raw instructions, credentials or gateway output.
It prevents replay after ambiguous submission and blocks the project pending
reconciliation; terminal outputs can be retrieved again from the simulated
gateway while available.

The gateway output is intentionally marked untrusted and unverified. Approval
and clarification responses are not implemented. Stop is a request, not proof
of cancellation. Real worker plumbing, gateway authentication, live capability
and isolation tests, report redaction, reconciliation and durable transfer to
the central controller are still required before enabling live transport.

## Compatibility findings from a read-only staging assessment
A supplied assessment of Hermes v0.22.2 reports authenticated loopback HTTP,
asynchronous runs, run status/stop, session resources and explicit session
continuity, approval events/responses, and durable idempotency advertised
with a finite 86,400-second retention. It reports no native clarification
API in this installed build. Clarification must use explicit conversational
follow-up, not fabricated endpoint calls.

The probe now normalizes the observed approval-response and session-resource
flag names and idempotency metadata, without treating an advertisement as
actual enforcement. Named profile routing uses an explicit validated local
profile segment and never falls back to a default profile on authentication
or other errors. The assessment is user-supplied evidence, not an independent
live execution test by this project.

The gateway is non-root but uses a normal operator account, and the default
profile has broad tools and shared session-level access for key holders.
A separate profile key does not prove OS isolation or sufficient run/session
authorization. Do not connect the default operator profile to the remote MCP.
Prefer an independently restricted execution identity/workspace and dedicated
bridge profile/key or service. Reuse an existing separate profile only if its
actual tool permissions, execution identity and session/run access boundaries
are independently validated. No raw gateway credential is exposed to MCP.
Keep the bridge environment separate from the installed Hermes Python/MCP SDK
environment; do not upgrade Hermes simply to align dependencies.

Before enabling live runs, require an authorized restricted staging target,
sanitized profile-specific capability evidence, and a harmless run verifying
workspace, identity and session ownership. No privileged action or approval
response is enabled. No private host, user, account, credential, raw session
identifier or exact deployment configuration is recorded here.
