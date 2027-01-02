"""Offline policy contract: trusted inputs only, no authentication or execution."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest
from zoneinfo import ZoneInfo

from bridge.privilege_policy import (
    PrivilegeGrant, OperationRequest, Approval, grant_is_active, may_execute_privileged,
)


class PrivilegePolicyReferenceTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2027, 1, 2, 11, 0, tzinfo=timezone.utc)
        self.grant = PrivilegeGrant("grant-1", "owner", "vps", self.start)
        self.request = OperationRequest("req-1", "owner", "vps", "site",
                                        "restart_managed_service", "service-a")
        self.approval = Approval("approval-1", "grant-1", self.request, self.start)
        self.allowed = frozenset({
            ("vps", "site", "restart_managed_service", "service-a"),
            ("vps", "site", "inspect_managed_service", "service-a"),
        })

    def active(self, grant=None, **kw):
        args = dict(owner="owner", server="vps", now=self.start)
        args.update(kw)
        return grant_is_active(self.grant if grant is None else grant, **args)

    def permit(self, **kw):
        args = dict(grant=self.grant, request=self.request, approval=self.approval,
                    now=self.start, allowed_operations=self.allowed)
        args.update(kw)
        return may_execute_privileged(**args)

    def test_fresh(self): self.assertTrue(self.active())
    def test_just_before_expiry(self): self.assertTrue(self.active(now=self.start+timedelta(hours=24,microseconds=-1)))
    def test_expiry_boundary(self): self.assertFalse(self.active(now=self.start+timedelta(hours=24)))
    def test_future_auth(self): self.assertFalse(self.active(now=self.start-timedelta(seconds=1)))
    def test_wrong_owner(self): self.assertFalse(self.active(owner="other"))
    def test_wrong_server(self): self.assertFalse(self.active(server="another"))
    def test_revoked(self): self.assertFalse(self.active(replace(self.grant,revoked=True)))
    def test_naive_timestamp(self): self.assertFalse(self.active(now=self.start.replace(tzinfo=None)))
    def test_naive_grant(self): self.assertFalse(self.active(replace(self.grant,authenticated_at=self.start.replace(tzinfo=None))))
    def test_no_grant(self): self.assertFalse(self.permit(grant=None))
    def test_elapsed_utc_not_wall_time_across_dst(self):
        tz=ZoneInfo("America/New_York")
        start=datetime(2027,11,6,12,tzinfo=tz)
        now=datetime(2027,11,7,11,tzinfo=tz)
        self.assertFalse(self.active(replace(self.grant,authenticated_at=start),now=now))

    def test_approved(self): self.assertTrue(self.permit())
    def test_low_risk_without_approval(self):
        self.assertTrue(self.permit(request=replace(self.request,operation="inspect_managed_service"),approval=None))
    def test_high_risk_without_approval(self): self.assertFalse(self.permit(approval=None))
    def test_unknown_operation_even_if_configured(self):
        request=replace(self.request,operation="arbitrary_shell")
        self.assertFalse(self.permit(request=request,approval=replace(self.approval,request=request),
                                    allowed_operations=frozenset({("vps","site","arbitrary_shell","service-a")})))
    def test_not_allowlisted(self): self.assertFalse(self.permit(allowed_operations=frozenset()))
    def test_changed_request_fields(self):
        for fields in ({"request_id":"req-2"},{"owner":"other"},{"server":"other"},
                       {"project":"other"},{"target":"service-b"}):
            with self.subTest(fields=fields):
                self.assertFalse(self.permit(request=replace(self.request,**fields)))
    def test_new_grant_cannot_reuse_approval(self):
        self.assertFalse(self.permit(grant=replace(self.grant,grant_id="grant-2")))
    def test_approval_consumed_or_revoked(self):
        for field in ("consumed","revoked"):
            self.assertFalse(self.permit(approval=replace(self.approval,**{field:True})))
    def test_approval_exact_expiry_and_before(self):
        self.assertTrue(self.permit(now=self.start+timedelta(minutes=5,microseconds=-1)))
        self.assertFalse(self.permit(now=self.start+timedelta(minutes=5)))
    def test_approval_before_grant_or_future(self):
        for ts in (self.start-timedelta(seconds=1),self.start+timedelta(seconds=1)):
            self.assertFalse(self.permit(approval=replace(self.approval,approved_at=ts)))
    def test_approval_does_not_extend_grant(self):
        end=self.start+timedelta(hours=24)
        self.assertFalse(self.permit(now=end,approval=replace(self.approval,approved_at=end-timedelta(seconds=1))))
    def test_bad_target_even_if_configured(self):
        request=replace(self.request,target="../service")
        self.assertFalse(self.permit(request=request,approval=replace(self.approval,request=request),
            allowed_operations=frozenset({("vps","site","restart_managed_service","../service")})))
    def test_invalid_boolean_states_fail_closed(self):
        self.assertFalse(self.permit(grant=replace(self.grant,revoked=None)))
        self.assertFalse(self.permit(approval=replace(self.approval,consumed=None)))
