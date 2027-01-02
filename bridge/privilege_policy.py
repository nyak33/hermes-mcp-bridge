"""Offline privilege policy reference. Not an authentication or execution layer.

All state must come from a trusted authorization ledger, not a model or request
body. No command execution, network, sudo, token verification, persistence or
consumption is performed here. Do not use this predicate alone to authorize work.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re

WINDOW = timedelta(hours=24)
APPROVAL_WINDOW = timedelta(minutes=5)
# Example capability IDs for contract tests only, not enabled VPS operations.
RISK = {
    "inspect_managed_service": False,
    "restart_managed_service": True,
}


@dataclass(frozen=True)
class PrivilegeGrant:
    grant_id: str
    owner: str
    server: str
    authenticated_at: datetime
    revoked: bool = False


@dataclass(frozen=True)
class OperationRequest:
    request_id: str
    owner: str
    server: str
    project: str
    operation: str
    target: str


@dataclass(frozen=True)
class Approval:
    approval_id: str
    grant_id: str
    request: OperationRequest
    approved_at: datetime
    consumed: bool = False
    revoked: bool = False


def utc(value: datetime) -> datetime | None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(timezone.utc)


def identifier(value: str) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", value) is not None


def grant_is_active(grant: PrivilegeGrant | None, *, owner: str, server: str,
                    now: datetime) -> bool:
    if not isinstance(grant, PrivilegeGrant) or grant.revoked is not False:
        return False
    if not all(identifier(x) for x in (grant.grant_id, owner, server)):
        return False
    if grant.owner != owner or grant.server != server:
        return False
    instant, authenticated = utc(now), utc(grant.authenticated_at)
    return (instant is not None and authenticated is not None
            and timedelta(0) <= instant-authenticated < WINDOW)


def may_execute_privileged(*, grant: PrivilegeGrant | None,
                           request: OperationRequest, approval: Approval | None,
                           now: datetime,
                           allowed_operations: frozenset[tuple[str, str, str, str]]) -> bool:
    """Reference decision only. Recheck and consume atomically before execution.

    The allowlist is trusted server configuration. A target is an opaque
    configured ID, never a path, shell argument, service name or command.
    """
    if not isinstance(request, OperationRequest):
        return False
    if not all(identifier(x) for x in (request.request_id, request.owner,
                                        request.server, request.project,
                                        request.operation, request.target)):
        return False
    if not grant_is_active(grant, owner=request.owner, server=request.server, now=now):
        return False
    risk = RISK.get(request.operation)
    if risk is None or (request.server, request.project, request.operation, request.target) not in allowed_operations:
        return False
    if not risk:
        return True
    if (not isinstance(approval, Approval) or not identifier(approval.approval_id)
            or approval.revoked is not False or approval.consumed is not False
            or approval.grant_id != grant.grant_id or approval.request != request):
        return False
    instant, approved, authenticated = utc(now), utc(approval.approved_at), utc(grant.authenticated_at)
    return (approved is not None and authenticated <= approved <= instant
            and instant-approved < APPROVAL_WINDOW)
