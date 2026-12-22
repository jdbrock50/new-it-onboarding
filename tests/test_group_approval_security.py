"""Security regression tests using isolated audit files and no directory access."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src import audit, group_approval as approval, group_approval_reporting as reporting
from src.group_catalog import GroupPolicy
from src.group_recommendations import GroupRecommendation, GroupRecommendationResult

IDENTIFIER = "fictional-001"
EMPLOYEE = "employee@example.org"
GROUP = "teachers@example.org"
ADMIN = "Test Administrator"


def recommendations(**overrides):
    item = {
        "email": GROUP, "name": "Teachers", "policy": GroupPolicy.IT_APPROVAL,
        "reason": "Fictional recommendation",
    }
    return GroupRecommendationResult((GroupRecommendation(**{**item, **overrides}),))


class TestGroupApprovalSecurity(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        for key, value in (("DATA_DIR", root), ("AUDIT_FILE", root / "audit.jsonl")):
            patcher = patch.object(audit, key, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def start(self, **overrides):
        fields = {
            "onboarding_id": IDENTIFIER, "employee_email": EMPLOYEE,
            "administrator_name": ADMIN, "recommendations": recommendations(),
        }
        return approval.start_group_approval_review(**{**fields, **overrides})

    def decide(self, review, **overrides):
        fields = {
            "group_email": GROUP, "decision": approval.GroupDecision.APPROVED,
            "administrator_name": ADMIN,
        }
        approval.record_group_decision(review, **{**fields, **overrides})

    def complete(self, review):
        approval.complete_group_approval_review(review, administrator_name=ADMIN)

    def reopen(self, review):
        approval.reopen_group_approval_review(review, administrator_name=ADMIN, reopen_reason="Recheck")

    def restore(self):
        return approval.restore_group_approval_review(onboarding_id=IDENTIFIER)

    def test_start_validates_identity_and_attribution_before_writing(self):
        cases = (
            {"onboarding_id": None}, {"onboarding_id": "a\nb"},
            {"employee_email": "not-mail"}, {"employee_email": "user\x1b@example.org"},
            {"administrator_name": 12}, {"administrator_name": "a" * 1025},
            {"administrator_name": "Admin\x1b"}, {"recommendations": None},
            {"recommendations": GroupRecommendationResult([object()])},
            {"recommendations": GroupRecommendationResult((None,))},
            {"recommendations": recommendations(inherited="yes")},
            {"recommendations": recommendations(policy=[])},
            {"recommendations": recommendations(email="not-mail")},
            {"recommendations": recommendations(name="Bad\x1bname")},
            {"recommendations": recommendations(reason=" ")},
        )
        for fields in cases:
            with self.subTest(fields=fields):
                with self.assertRaises(approval.GroupApprovalError):
                    self.start(**fields)
                self.assertFalse(audit.AUDIT_FILE.exists())

    def test_valid_review_normalizes_inputs_and_restores_revision(self):
        review = self.start(onboarding_id=" " + IDENTIFIER + " ",
                            employee_email=EMPLOYEE.upper(), administrator_name=" Admin ")
        self.assertEqual(review.revision, 1)
        self.decide(review, group_email=GROUP.upper(), notes=" Note ")
        self.complete(review)
        self.reopen(review)
        self.decide(review, decision="rejected", change_reason=" Change ")
        self.complete(review)
        restored = self.restore()
        self.assertEqual(restored, review)
        self.assertEqual(restored.revision, 6)
        self.assertEqual(restored.reopen_count, 1)
        events = audit.load_audit_events()
        self.assertEqual(events[0]["details"]["administrator_name"], "Admin")
        self.assertEqual(events[1]["details"]["notes"], "Note")
        self.assertEqual(events[4]["details"]["change_reason"], "Change")
        self.assertEqual(reporting.generate_group_approval_report().total_reopenings, 1)

    def test_draft_cannot_append_orphan_decision(self):
        draft = approval.create_group_approval_review(
            onboarding_id=IDENTIFIER, employee_email=EMPLOYEE,
            recommendations=recommendations(),
        )
        before = deepcopy(draft)
        with self.assertRaises(approval.GroupApprovalError):
            self.decide(draft)
        self.assertFalse(audit.AUDIT_FILE.exists())
        self.assertEqual(draft, before)

    def test_modified_identity_policy_and_prior_decisions_cannot_be_saved(self):
        self.start()
        for field, value in (("employee_email", "other@example.org"), ("revision", 17)):
            with self.subTest(field=field):
                forged = self.restore()
                setattr(forged, field, value)
                before = audit.AUDIT_FILE.read_bytes()
                with self.assertRaises(approval.GroupApprovalError):
                    self.decide(forged)
                self.assertEqual(audit.AUDIT_FILE.read_bytes(), before)
        forged = self.restore()
        forged.groups[GROUP].policy = GroupPolicy.AUTOMATIC
        with self.assertRaises(approval.GroupApprovalError):
            self.decide(forged)
        forged = self.restore()
        forged.groups[GROUP].decision = approval.GroupDecision.APPROVED
        with self.assertRaises(approval.GroupApprovalError):
            self.complete(forged)
        self.assertEqual(len(audit.load_audit_events()), 1)

    def test_stale_review_rejected_even_if_decisions_return_to_same_state(self):
        review = self.start()
        self.decide(review)
        stale = self.restore()
        self.decide(review, decision="rejected", change_reason="Correction")
        self.decide(review, change_reason="Correction rechecked")
        self.assertEqual(stale.groups, review.groups)
        before = audit.AUDIT_FILE.read_bytes()
        with self.assertRaisesRegex(approval.GroupApprovalError, "Restore it again"):
            self.complete(stale)
        self.assertEqual(audit.AUDIT_FILE.read_bytes(), before)

    def test_stale_reopen_and_stale_decision_are_rejected(self):
        review = self.start()
        stale = self.restore()
        self.decide(review)
        with self.assertRaises(approval.GroupApprovalError):
            self.decide(stale)
        self.complete(review)
        stale = self.restore()
        self.reopen(review)
        self.complete(review)
        before = audit.AUDIT_FILE.read_bytes()
        with self.assertRaises(approval.GroupApprovalError):
            self.reopen(stale)
        self.assertEqual(audit.AUDIT_FILE.read_bytes(), before)

    def test_invalid_live_text_does_not_write(self):
        review = self.start()
        before = audit.AUDIT_FILE.read_bytes()
        for fields in (
            {"group_email": None}, {"administrator_name": "\x1bAdmin"},
            {"notes": []}, {"notes": "line\nline"}, {"decision": []},
            {"change_reason": "bad\x1b"},
        ):
            with self.subTest(fields=fields):
                with self.assertRaises(approval.GroupApprovalError):
                    self.decide(review, **fields)
                self.assertEqual(audit.AUDIT_FILE.read_bytes(), before)
        self.decide(review)
        before = audit.AUDIT_FILE.read_bytes()
        with self.assertRaises(approval.GroupApprovalError):
            approval.complete_group_approval_review(review, administrator_name=ADMIN, notes="bad\nnotes")
        self.assertEqual(audit.AUDIT_FILE.read_bytes(), before)
        self.complete(review)
        before = audit.AUDIT_FILE.read_bytes()
        with self.assertRaises(approval.GroupApprovalError):
            approval.reopen_group_approval_review(review, administrator_name=ADMIN, reopen_reason="bad\nreason")
        with self.assertRaises(approval.GroupApprovalError):
            approval.reopen_group_approval_review(review, administrator_name=ADMIN, reopen_reason="Valid", notes=None)
        self.assertEqual(audit.AUDIT_FILE.read_bytes(), before)

    def test_replay_rejects_wrong_metadata_invalid_actor_and_counts(self):
        review = self.start()
        self.decide(review)
        self.complete(review)
        self.reopen(review)
        self.decide(review, decision="rejected", change_reason="Correction")
        good = audit.load_audit_events()
        cases = [
            (0, "administrator_name", ""), (0, "total_groups", True),
            (0, "total_groups", 1.0), (0, "onboarding_id", IDENTIFIER + " "),
            (1, "group_name", "Other"), (1, "group_policy", "automatic"),
            (1, "administrator_name", None), (1, "notes", "x\ny"),
            (2, "total_groups", True), (2, "administrator_name", " "),
            (3, "total_groups", 1.0), (3, "reopen_reason", "x\ny"),
            (4, "change_reason", "bad\x1b"), (4, "administrator_name", "x" * 1025),
        ]
        before = audit.AUDIT_FILE.read_bytes()
        for index, key, value in cases:
            with self.subTest(index=index, key=key, value=value):
                corrupt = deepcopy(good)
                corrupt[index]["details"][key] = value
                with patch.object(approval, "load_audit_events", return_value=corrupt):
                    with self.assertRaises(approval.GroupApprovalError):
                        self.restore()
                with patch.object(reporting, "load_audit_events", return_value=corrupt):
                    with self.assertRaises(approval.GroupApprovalError):
                        reporting.generate_group_approval_report()
                self.assertEqual(audit.AUDIT_FILE.read_bytes(), before)

    def test_replay_rejects_valid_but_wrong_previous_decision(self):
        """Reach the previous-state guard with otherwise valid audit metadata."""
        review = self.start()
        self.decide(review)
        legitimate = audit.load_audit_events()[-1]
        # The stored decision is APPROVED, not DEFERRED. All other event
        # fields match the creation snapshot and the requested transition.
        audit.record_audit_event(
            "group_decision_changed",
            employee_email=EMPLOYEE,
            details={
                **legitimate["details"],
                "previous_decision": "deferred",
                "new_decision": "rejected",
                "change_reason": "Fictional correction",
            },
        )
        before = audit.AUDIT_FILE.read_bytes()
        original_review = deepcopy(review)
        message = "Decision history does not match previous state"
        with self.assertRaisesRegex(approval.GroupApprovalError, message):
            self.restore()
        with self.assertRaisesRegex(approval.GroupApprovalError, message):
            reporting.generate_group_approval_report()
        with self.assertRaisesRegex(approval.GroupApprovalError, message):
            self.complete(review)
        self.assertEqual(review, original_review)
        self.assertEqual(audit.AUDIT_FILE.read_bytes(), before)

    def test_replay_rejects_unidentified_and_unknown_group_events(self):
        self.start()
        good = audit.load_audit_events()
        for event_type in ([], None, "group_review_creatd", "group_decision_invalid"):
            with self.subTest(event_type=event_type):
                events = [*good, {"event_type": event_type, "details": {}}]
                with self.assertRaises(approval.GroupApprovalError):
                    approval.validate_group_review_history(events)

    def test_replay_rejects_invalid_creation_addresses_and_display_text(self):
        self.start()
        good = audit.load_audit_events()
        for field, value in (("employee_email", EMPLOYEE.upper()), ("employee_email", "bogus")):
            with self.subTest(field=field, value=value):
                malformed = deepcopy(good)
                malformed[0][field] = value
                with self.assertRaises(approval.GroupApprovalError):
                    approval.validate_group_review_history(malformed)
        for field, value in (("group_email", "bogus"), ("reason", "bad\x1b"), ("group_name", " ")):
            with self.subTest(field=field, value=value):
                malformed = deepcopy(good)
                malformed[0]["details"]["groups"][0][field] = value
                with self.assertRaises(approval.GroupApprovalError):
                    approval.validate_group_review_history(malformed)

    def test_any_orphaned_event_blocks_start_restore_and_report(self):
        self.start()
        for event_type in ("group_decision_recorded", "group_decision_changed", "group_review_completed", "group_review_reopened"):
            with self.subTest(event_type=event_type):
                snapshot = audit.load_audit_events()
                orphan = {"event_type": event_type, "employee_email": EMPLOYEE,
                          "details": {"onboarding_id": "missing"}}
                before = audit.AUDIT_FILE.read_bytes()
                with patch.object(approval, "load_audit_events", return_value=[*snapshot, orphan]):
                    with self.assertRaisesRegex(approval.GroupApprovalError, "without a review creation"):
                        self.restore()
                    with self.assertRaises(approval.GroupApprovalError):
                        self.start(onboarding_id="missing")
                with patch.object(reporting, "load_audit_events", return_value=[*snapshot, orphan]):
                    with self.assertRaises(approval.GroupApprovalError):
                        reporting.generate_group_approval_report()
                self.assertEqual(audit.AUDIT_FILE.read_bytes(), before)

    def test_report_uses_one_snapshot_without_reloading_per_review(self):
        self.start()
        self.start(onboarding_id="another", employee_email="other@example.org")
        snapshot = audit.load_audit_events()
        with (
            patch.object(reporting, "load_audit_events", return_value=snapshot) as read,
            patch.object(approval, "load_audit_events", side_effect=AssertionError("Unexpected re-read")),
        ):
            report = reporting.generate_group_approval_report()
        read.assert_called_once_with()
        self.assertEqual(report.total_reviews, 2)
        self.assertEqual(report.not_reviewed, 2)
