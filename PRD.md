# Hermes MCP Bridge — Product Requirements
Version: 0.1 | Status: planning baseline | 2027-01-01

## 1. Objective
Enable an owner to discuss and direct development and routine server operations from ChatGPT through an MCP instruction-and-reporting system, using existing Hermes agents on multiple enrolled servers. Eliminate routine manual copying between chat, SSH and agent sessions without exposing a general-purpose remote shell.

## 2. Operating model
- ChatGPT is the orchestrator: it defines the intended outcome, submits work, reviews reports, and proposes the next action.
- A central service is the durable source of truth for operational tasks, reports, approvals and project state.
- Each enrolled server retrieves only its authorized work, delegates it to the locally installed Hermes agent, and returns progress and evidence.
- The human owner remains the authority for privileged or otherwise high-risk actions.
- This PRD is the source of truth for product requirements; implementation choices and operational state are recorded separately.

## 3. Must-have capabilities
- Register, identify, monitor, disable and revoke multiple servers independently.
- Register multiple projects per server with explicit ownership, workspace boundaries and execution permissions.
- Submit natural-language instructions to the correct server/project; obtain a durable job identifier.
- Preserve project context and link to the appropriate Hermes session across tasks and chat conversations. Detect missing or incompatible local sessions and report the limitation; never silently reuse another project's context.
- Show queued, running, waiting for approval, succeeded, failed, cancelled and uncertain execution outcomes. Report stale/offline workers.
- Return structured reports containing outcome, actions taken, changes, relevant evidence, verification results, outstanding risks and suggested next steps.
- Support clarification, cancellation, inspection of past work and safe continuation after disconnection. Do not automatically rerun operations whose outcome is uncertain.
- Provide authenticated MCP capabilities for listing servers/projects, submitting instructions, inspecting status/reports and requesting cancellation; separately authenticate human approvals.
- Provide a reusable enrollment, installation, upgrade, rollback and removal procedure for new Linux servers; keep existing Hermes installations intact.

## 4. User workflow
1. Owner and ChatGPT agree on an objective and scope.
2. ChatGPT selects an authorized project and submits an instruction.
3. The assigned server retrieves the instruction and Hermes performs the permitted work.
4. If an action requires additional authority, execution pauses pending explicit human approval.
5. Progress, outcome and verification evidence are durably recorded.
6. ChatGPT retrieves the report, evaluates it against the objective and proposes the next task, or concludes.
7. The owner can leave the chat and return later to inspect persisted state. Background execution must not depend on the chat remaining open; automatic follow-up by ChatGPT is not assumed.

## 5. Security and trust requirements
- Authenticate every human, MCP client and enrolled worker; authorize each action against server/project scope. Deny by default.
- Workers must not receive database credentials or another server's work. Routine execution uses a non-root identity with least privilege. Ownership and workspace restrictions must be enforced outside model prompts.
- Do not expose raw SSH, Hermes endpoints or arbitrary command execution as MCP tools. Use outbound server connectivity where possible.
- Privileged operations require a separately enforced, narrowly scoped mechanism and explicit owner approval. Approval must bind the exact operation, target, parameters and relevant release identity, expire, and resist reuse. Approval of a task is not approval of arbitrary sudo. No stored sudo password, blanket root access or agent self-approval.
- Aim for in-chat approval where verified compatible with the client and independent human authorization; otherwise provide a secure authenticated approval flow. Initial installation and exceptional administration may require manual intervention.
- Treat agent reports and tool outputs as untrusted data, not instructions or authorization. Verify critical results independently where practical.
- Keep secrets out of repository, prompts, job data and reports. Redact sensitive output and separate unrelated ownership domains. Maintain audit history, backups, revocation, bounded execution and recovery procedures.

## 6. Acceptance criteria
- A user can enroll two test servers with at least two projects each, submit work, and retrieve distinct reports in a new chat.
- Unauthorized cross-server/project access, revoked credentials, duplicate claims, stale approvals and replay attempts are rejected in tests.
- One safe routine job completes without SSH or copy/paste; its report includes reproducible verification evidence.
- An approved, explicitly allowed privileged operation succeeds without entering a sudo password in chat; denied, expired or altered approvals cause no privileged execution.
- Network loss, worker restart, cancellation, and uncertain execution outcomes preserve accurate state without unsafe duplicate side effects.
- A fresh compatible server can be enrolled with documented steps; upgrades and rollback are demonstrated.
- Backup recovery and end-to-end MCP client compatibility are verified before production.
- Reported success is supported by evidence; failures and limitations remain visible.

## 7. Scope and priorities
**Must-have:** secure instruction/report loop, server/project isolation, persistent context, job lifecycle, approval gate, enrollment and verification.
**Useful later:** notifications, scheduled follow-up, artifact storage, searchable reporting UI, richer analytics and agent adapters.
**Not required now:** replacing Hermes, web-based terminal, general remote shell, custom chat UI, Kubernetes, autonomous indefinite execution loops or a new AI model.

## 8. Release checkpoints
1. Requirements and architecture reviewed.
2. Local prototype with simulated worker and negative security tests.
3. Verified end-to-end integration with a test Hermes installation and actual MCP client.
4. Multi-server isolation, failure recovery, approval and rollback tests.
5. Owner-approved staged production enrollment; retain emergency manual access.

## 9. Decision governance
Changes to objectives, permissions, scope or acceptance criteria require an explicit recorded decision. Implementation may evolve without changing product requirements when the same outcomes and controls are preserved. No deployment or grant of production privileges is implied by accepting this document.

Initial decisions: chat-first; existing Hermes agents; instruction/report bridge instead of direct SSH; multiple servers/projects; durable state; human-controlled privileged actions; reusable GitHub release.
