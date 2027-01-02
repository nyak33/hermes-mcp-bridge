# Dedicated Hermes staging boundary

Status: feasibility assessed; administrator maintenance and runtime verification pending.

## Decision from the supplied staging assessment
An existing separate Hermes profile has a separate state directory but shares
the operator OS identity and gateway process. Its profile API key is not
configured, its local terminal uses operator permissions, and its toolset
policy is not explicitly restricted. It is not an acceptable execution boundary.

Recommended: an independent non-root OS service account, independent Hermes
runtime and state, dedicated loopback listener and key, explicitly approved
workspace, and separate systemd service. Keep existing Hermes messaging and
gateway services untouched. Do not copy the existing agent's environment,
tokens, sessions, skills or memories. The assessment reported that one-time
administrator commands require a password; no passwordless root path or
privileged change is assumed.

## Administrator maintenance gate (not performed)
- Review the proposed account, ownership paths, independent gateway port and
  unit before installation. Provision a locked, non-login service identity
  without sudo or docker group membership; explicit restricted directories.
- Install the approved pinned upstream Hermes build into that identity's own
  environment. Verify source integrity and exact service command. Do not
  install unreviewed remote code as root.
- Provision only the required provider credential and a new independent API
  key through local protected configuration; never send them in chat.
- Use a separate administrator-owned systemd service with a non-root User,
  conservative resource limits, user-home isolation and narrowly scoped
  writable locations where compatible. Distinct UID alone does not restrict
  world-readable files or guarantee per-project workspace confinement.
- Start with a minimal, explicitly verified staging toolset. No terminal,
  browser, code execution, delegation, messaging, scheduling or skills
  installation for the first harmless prompt. Confirm disabled features do
  not silently fall back to defaults. Add only the capabilities needed for
  the next controlled test. Terminal and privileged helper remain separate gates.
- Verify the new service identity, no sudo/docker access, approved tools,
  exact file and workspace boundaries, loopback bind, unauthorized 401,
  independently authenticated test, old gateway service health and rollback.
- Never weaken existing permissions or use a shared operator key to avoid
  the administrator step. If an already authorized rootless container runtime
  exists, evaluate it separately; do not add Docker access as a shortcut.

## Integration sequence
1. Prepare reviewed installer and verify target and administrator decision.
2. Install/verify restricted Hermes environment using approved maintenance.
3. Run harmless test, session continuity and isolation checks.
4. Enable real worker integration only after actual acceptance.
5. Remote MCP OAuth remains independent; no public raw Hermes/SSH endpoint.
6. Privileged operations remain future work, separately authorized through a
   restricted helper rather than granting the agent account root.

This document is sanitized. No private host account name, credential, session
identifier, actual port, provider configuration or private report is committed.
