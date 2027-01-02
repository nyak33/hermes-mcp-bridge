# Production gates — January 2027

One private ChatGPT MCP application for multiple servers/projects. Use the
existing VPS for an isolated first acceptance deployment, not a second VPS.
Keep the existing Hermes and Telegram services untouched. Preserve the PRD
as the objective/source of truth; this document records implementation gates.

## Offline privilege policy

The reference code in bridge/privilege_policy.py is deliberately disconnected
from any endpoint or executor. Fresh independently authenticated owner identity
is required for a server-scoped grant; normal non-root tasks are independent
of the grant. The window is 24 elapsed hours from authentication, without a
sliding renewal. An unknown operation is denied. A high-risk action requires
a separate approval bound to the exact immutable owner, server, project,
request ID, operation, target and grant instance. The proposed approval
lifetime is five minutes, limited further by the grant's expiry. Consumed or
revoked approvals are denied. Example capability IDs are contract tests, not
real enabled privileged actions.

Before connecting this policy to execution:
- Validate authentic issuer, audience, signature, expiry and fresh interactive
  authentication; no SSO-based automatic extension of the privilege window.
- Store grant/approval/request state in a durable ledger; never accept the
  decision inputs directly from model-submitted fields.
- Enforce atomic single-use consumption, current revocation and authorization
  immediately before execution; concurrent callers must not execute twice.
- Use a dedicated minimal local privileged worker and typed fixed operations
  with independently protected executable/config paths. No arbitrary shell,
  root Hermes, password storage or unrestricted sudo.
- Verify separate human approval and offline/failure denial before enabling.

OWASP transaction authorization guidance:
https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html

## Recovery

The disposable GitHub Docker workflow takes a custom-format PostgreSQL logical
dump with the controller stopped, recreates its disposable database volume,
restores the dump, restarts the controller and verifies prior report history,
dynamic owner grants, revoked bootstrap and rotated credentials, and a working
replacement worker. It only handles synthetic CI data and runs no Hermes jobs.
Do not use this workflow as a production restore procedure.

An older backup can omit newer revocations: never reopen an ingress or worker
after restoring a stale backup until authorization state is reconciled against
a trusted independent revocation record and credentials/privilege grants are
reissued as necessary. Encrypted off-host backups, retention, RPO/RTO,
independent revocation reconciliation and operational restore drills remain
production prerequisites. Do not put real backup data into GitHub artifacts.

## Remote integration gates

Cloudflare Tunnel and Access email OTP are proposed ingress and interactive
step-up mechanisms, not evidence of ChatGPT OAuth compatibility. Verify actual
remote MCP OAuth with validated access tokens, server-side identity mapping,
PKCE and revocation. Enrollment requires a one-time admin-installed non-root
worker with unique server/project scope and a secure provisioning channel.
Complete a harmless live round trip with the isolated Hermes runtime before
public ingress; then actual ChatGPT client login and privilege-denial tests.
No production changes until these checks and an approved administrator setup.
