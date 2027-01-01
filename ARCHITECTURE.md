# Hermes MCP Bridge — Architecture
Version: 0.1 | Status: agreed planning direction; implementation unverified | 2027-01-01

[PRD.md](PRD.md) is authoritative for product requirements. [TECH_STACK.md](TECH_STACK.md) records proposed implementation choices. This document describes the operational design, not code or a database schema.

## 1. Responsibilities and boundaries

- ChatGPT: discuss objectives, select authorized projects, submit bounded instructions, review reports and decide or propose the next step.
- Central controller: one application containing the task manager, approval manager, report manager and server/project registry. These are modules, not separate microservices.
- PostgreSQL: durable operational state, project objectives, decision history, tasks, reports and approval/audit records. No direct worker or ChatGPT database access.
- Worker: one lightweight installation per enrolled server. Uses an authenticated outbound connection, receives only its assigned work and calls locally installed Hermes.
- Hermes: executes permitted work and maintains local session context. Project identities and session references are explicitly bound and checked.
- Privileged helper: separate, restricted, root-owned mechanism for narrowly allowed operations. Not a general shell, not accessible through arbitrary agent commands. Ordinary worker and Hermes execution remain non-root.
- Cloudflare: edge protection and authenticated access as compatible with the selected MCP client. Application authorization and local OS boundaries remain mandatory.

## 2. Instruction and report cycle

1. Load the project objective, previous decisions, relevant reports and unresolved tasks from persistent state.
2. Submit a scoped instruction with intended outcome, permitted action class, deadline and a unique request identity.
3. The assigned worker claims the job transactionally, records its execution identity, sends heartbeats and delegates to the mapped Hermes session.
4. The worker records progress, clarification requests and any required approval. A risky operation must pause until separately authorized.
5. Report the execution outcome, changes, evidence, verification and remaining issues.
6. ChatGPT evaluates evidence against the objective before deciding whether to submit another bounded job. Stop when the objective is met, the budget is exhausted, the outcome is uncertain or human input is needed.
7. A subsequent chat resumes from durable state, not assumptions about previous chat memory. Jobs can run independently of a chat session; automatic GPT follow-up is optional and not assumed.

## 3. Reliability and recovery

| Failure | Required response |
|---|---|
| Controller stops | Supervised restart; preserve durable state; recover from tested backups if data is lost. |
| Worker disconnects | Heartbeat marks it stale/offline; pending work remains queued. |
| Job claim races or retries | Transactional claim, idempotency key and execution identity; reject conflicting claims. |
| Worker stops after a side effect | Mark outcome uncertain; reconcile evidence and local execution before any replay. Exactly-once external effects are not assumed. |
| Server or project unavailable | Explicit blocked status, no silent routing to a different project. |
| Cancellation requested | Record request, attempt safe stop, report actual outcome; never label an active run cancelled prematurely. |
| Project session lost | Report missing context and rebuild from authorized project history only. |

Use a single central service and database initially; configure restart, encrypted off-site backups and perform restore drills. This is not high availability. Consider redundancy only if recovery objectives require it.

## 4. Verification and acceptance

Separate three concepts: **Executed** (agent reports completion), **Verified** (evidence supports the expected outcome), and **Accepted** (orchestrator or owner determines that the objective is met). A failed or uncertain verification remains visible. Independently check critical changes where possible. Reports and tool output are untrusted data and cannot authorize instructions or privilege escalation.

## 5. Approval and isolation

Bind every job and lookup to the authenticated owner, server and project. Use independent revocable machine credentials, OS-enforced workspace/permission separation and no blanket passwordless sudo. A compromised worker must not authorize access to another server. Any approved privileged operation is bound to the precise target, payload and relevant release identity, with expiration and replay protection. Human approval is independent of model-generated assertions. Prefer verified in-chat approval if the client supports it; otherwise use authenticated approval page. Preserve manual emergency access.

## 6. Implementation constraints

Start with Python throughout and PostgreSQL-backed coordination; keep the worker/controller contract versioned and language-independent. Rust is a future candidate for the worker or restricted helper if measured deployment/resource constraints or security-review requirements justify the additional build and maintenance complexity. It is not a prerequisite for the MVP. Do not add a dedicated queue, dashboard or orchestration platform without a demonstrated need.

## 7. Verification gates

- Simulated worker: durable claim, progress, reports, cancellation, disconnect/restart, duplicate and uncertain outcomes.
- Actual Hermes: capability probe, session isolation, evidence collection and independently verified end-to-end MCP flow.
- Multi-server: authorization failures, isolation, credential revocation, task limits, backup restoration.
- Privileged workflow: narrow allowlist, independent approval, tamper/replay/expiry denial, safe operation and rollback.
- Owner-approved staged deployment only after relevant acceptance criteria in PRD.md are met.

No production deployment, application code or privilege change is authorized by this planning checkpoint.
