# Local simulation enrollment and rotation

The controller has a dedicated enrollment administrator credential. Fresh
staging initialization creates a private `admin.json` in addition to the
ordinary owner and worker files. Do not connect the admin credential to MCP,
Telegram, or Hermes. It is for local human-admin use only; these endpoints
are not MCP tools. Keep the controller on loopback. This is not a remote
enrollment protocol or a production identity system.

- POST /admin/servers/enroll (admin bearer): provide a unique server slug
  and a list of 1–20 unique project slugs. The controller registers the
  server and projects atomically, grants the designated owner access, and
  returns a random worker token once with Cache-Control: no-store.
- POST /admin/servers/{server}/rotate-worker (admin bearer): empty JSON
  rotates a registered enabled server's key. All previous server worker
  credentials are revoked. Running and cancellation-requested jobs become
  uncertain; no job is replayed. The replacement has the full server
  project scope, and heartbeat starts offline until it checks in.
- A disabled server requires an explicit JSON body with reenable=true
  during rotation. Disabling revokes existing credentials; it cannot
  stop an already-running remote process. Confirm the old execution
  actually stopped before resuming an uncertain project.

The administrator is separately configured and tied to an existing ordinary
owner credential; it can only rotate servers for which that owner has all
project scopes. Newly enrolled projects become visible to that owner without
restarting. Other owners and workers receive no new access. Token hashes for
worker credentials and dynamic owner grants persist in PostgreSQL; initial
bootstrap worker credentials and the admin/owner mapping are still in private
configuration. Editing that seed configuration does not rotate a worker.
Lost enrollment response: do not retry enrollment, rotate the server key.
Never print tokens or commit runtime JSON, and distribute replacement keys
only through an approved secure channel. Do not use the old database backup
as live authorization state without reviewing revocations.

Existing staging configs do not get an admin automatically. A new disposable
staging environment can be initialized; do not overwrite a working runtime.
Owner key rotation, secure remote provisioning, transport authentication,
audit trail, backup/restore revocation reconciliation and actual Hermes
integration remain open.
