# Development Roadmap
Version: 0.1 | Status: execution plan | 2027-01-01

## Objective
Deliver the smallest verified ChatGPT-to-Hermes instruction/report loop, then harden it for multi-server use and separately approved privileged operations. [PRD.md](PRD.md) is the requirements authority; [ARCHITECTURE.md](ARCHITECTURE.md) and [TECH_STACK.md](TECH_STACK.md) guide the implementation. Python only; no Rust.

## Milestones

### M0 — Planning baseline (done)
- PRD, architecture, technology direction and roadmap recorded in GitHub.
- Preserve the current documents as the initial reference; do not put implementation code in the PRD.

### M1 — Local instruction/report prototype
Deliver: controller, PostgreSQL-backed task storage, simulated worker and basic server/project registration. Initially no real shell, Hermes credentials, external endpoint or privileged execution.
Acceptance:
- Authorized client creates a bounded instruction, receives a job ID, and retrieves its final report.
- Worker receives only jobs within its scope. Unauthorized project access and duplicate claims are rejected.
- Restart preserves tasks and reports. Cancellation, expired jobs and unknown outcomes remain distinguishable.
- Automated tests exercise happy path and negative paths against PostgreSQL; record actual results.
- A fresh checkout has documented local startup and test commands.

### M2 — Existing Hermes integration
Deliver: adapter and local worker using the existing Hermes gateway/API.
Prerequisite: inspect the actual test Hermes version, interface, session controls and permission boundary.
Acceptance:
- Run a harmless task in a disposable non-root workspace; return verifiable evidence.
- Resume the correct Hermes session and demonstrate project isolation.
- Handle unreachable gateway, clarification, cancellation and missing sessions; do not replay uncertain external effects.
- Do not expose raw SSH, shell or the Hermes API publicly.

### M3 — Actual ChatGPT MCP connection
Deliver: authenticated remote MCP tools for scoped server/project discovery, instruction submission, report/status retrieval and cancellation.
Acceptance:
- Confirm OAuth and transport compatibility with the actual ChatGPT client.
- Complete a real safe instruction/report round trip from ChatGPT; a fresh chat can recover authorized project history.
- Verify unauthorized access denial, revoked credentials and untrusted-report handling.
- Protect origin through configured Cloudflare ingress and verify application authorization separately.

### M4 — Multi-server reliability and deployment package
Deliver: versioned enrollment, configuration, service installation, upgrade, rollback and removal; per-server scoped credentials and heartbeat.
Acceptance:
- Two test servers with two projects each; prove scope separation and revocation.
- Test disconnected/restarted workers, repeated requests, stale claims, uncertain side effects and time/operation limits.
- Prove backup restore, redaction, audit records and a clean installation and rollback without modifying existing Hermes setup unnecessarily.

### M5 — Restricted privilege and approval
Deliver: independent human approval flow and narrowly allowed privileged helper, normally disabled until configured.
Acceptance:
- A permitted benign privileged operation succeeds only with exact, valid, independently authenticated owner approval.
- Denied, missing, altered, expired and replayed approvals do not cause privileged action; no blanket sudo or secret in chat.
- Verify alternate authenticated approval page if the real ChatGPT client cannot provide independent inline approval.
- Complete isolation and negative security tests; document emergency manual recovery.

### M6 — Staged production rollout
Deliver: tagged release and owner-approved enrollment, one server at a time.
Acceptance:
- All applicable PRD criteria verified; open risks reviewed; backup/rollback rehearsed.
- Confirm service health, scoped execution and report retrieval after each enrollment.
- Stop and investigate if unexpected behavior occurs; preserve manual emergency access.

## Development discipline
- GitHub-first: use small reviewable changes, tests and versioned releases. Recommend private repository before implementation; no secrets or real infrastructure identifiers in commits.
- Keep implementation, test evidence and current status separate from the PRD.
- Record milestone status, test commands/results, decision changes, blockers and next action. Do not mark a milestone complete merely because code was written.
- Default to one controller, one database and one worker package. No dashboard, separate queue or additional language in MVP.
- Use existing Hermes and mature libraries; check compatibility and license obligations before adopting external code.
- No production root grant, enrollment or deployment without owner authorization.

## Current checkpoint
M0: documentation baseline. Next: M1 local simulated prototype. M2–M6 depend on actual integration credentials, test environment and compatibility checks. No production deployment or application verification has occurred.
