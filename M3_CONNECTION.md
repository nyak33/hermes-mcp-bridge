# M3 — MCP interface and remote connection gates

Status: local MCP protocol round-trip verified in CI; remote connection not configured.

## Local verified interface
Official Python MCP SDK 1.29.0, stdio entry point and in-memory protocol test:
- list_servers (read-only scoped heartbeat status)
- list_projects
- submit_instruction (explicit stable request key and bounded deadline)
- get_job
- get_report (untrusted worker report)
- list_project_jobs (bounded cursor pagination)
- cancel_job (request, not confirmation that execution stopped)

The MCP process forwards an explicit local owner credential to the loopback
controller. Server disable is an owner-admin API operation, not an MCP tool. Worker credentials, leases, sudo, approval and arbitrary shell tools
are not exposed. This single-owner local harness MUST NOT be exposed directly
as a remote shared server.

## Remote design
Implement Streamable HTTP and authenticate each MCP request. Map the verified
OAuth identity and scopes to the controller's project grants; do not trust
caller-supplied identities or a global shared owner token. Validate token
issuer, audience, expiration, scopes and revocation behavior. Keep worker
authentication separate. Return normalized, bounded, untrusted reports.

Options for private connectivity:
- Existing Cloudflare Tunnel + compatible Access OAuth/MCP integration:
  preferred initial direction because the project already selected Cloudflare.
- OpenAI Secure MCP Tunnel: investigate availability in the actual account
  and workspace as a possible alternative; authentication and authorization
  remain necessary.

Do not open the raw controller, database, Hermes API or SSH to the internet.
Do not conflate edge authentication with app-level authorization.

## Acceptance
1. Validate the chosen authentication provider's discovery and OAuth 2.1
   flow with the actual ChatGPT client and compatible MCP protocol SDK.
2. Verify missing, expired, wrong-audience and revoked access tokens and
   cross-user/project denial; prevent token leakage.
3. Connect a test ChatGPT custom MCP server, inspect only intended tools,
   submit a harmless simulated job, retrieve report and recover project history
   in a fresh chat; verify cancellation and client write confirmation behavior.
4. Only after these checks and separate live Hermes staging checks may actual
   server operations be enabled. Privileged approvals remain a later gate.

## Current documentation
- https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt
- https://developers.openai.com/plugins/build/auth
- https://developers.openai.com/plugins/build/mcp-server
- https://developers.cloudflare.com/cloudflare-one/changelog/access/

No external endpoint, OAuth provider, tunnel or actual ChatGPT connection has
been provisioned. Actual account/workspace capabilities remain unverified.
