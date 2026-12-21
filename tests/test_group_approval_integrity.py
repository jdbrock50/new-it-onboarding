"""Fail-closed validation of the local group approval audit lifecycle."""

from copy import deepcopy
from re import escape
from unittest import TestCase
from unittest.mock import patch

from src import group_approval as approval
from src.group_catalog import GroupPolicy
from src.group_recommendations import (
    GroupRecommendation,
    GroupRecommendationResult,
)

ONBOARDING_ID = "TEST-INTEGRITY-001"
EMPLOYEE = "employee@example.org"
GROUP = "teachers@example.org"
ADMIN = "Test Administrator"


def recommendations(email=GROUP, policy=GroupPolicy.AUTOMATIC):
    """Construct fictional recommendations without accessing Google Workspace."""
    return GroupRecommendationResult(
        recommendations=(
            GroupRecommendation(
                email=email,
                name="Teachers",
                policy=policy,
                reason="Fictional test recommendation",
            ),
        ),
    )


def event(event_type, **details):
    """Build an independent, fictional audit event."""
    return {
        "event_type": event_type,
        "employee_email": EMPLOYEE,
        "details": {"onboarding_id": ONBOARDING_ID, **details},
    }


def creation_event():
    return event(
        "group_review_created",
        administrator_name=ADMIN,
        new_status="in_progress",
        total_groups=1,
        groups=[
            {
                "group_email": GROUP,
                "group_name": "Teachers",
                "group_policy": GroupPolicy.AUTOMATIC.value,
                "reason": "Fictional test recommendation",
                "decision": "not_reviewed",
            },
        ],
    )


def decision_event(
    previous="not_reviewed",
    new="approved",
    event_type="group_decision_recorded",
    **overrides,
):
    details = {
        "group_email": GROUP,
        "group_name": "Teachers",
        "group_policy": GroupPolicy.AUTOMATIC.value,
        "previous_decision": previous,
        "new_decision": new,
        "administrator_name": ADMIN,
        "notes": "",
        "change_reason": "",
    }
    details.update(overrides)
    return event(event_type, **details)


def completion_event(**overrides):
    details = {
        "administrator_name": ADMIN,
        "previous_status": "in_progress",
        "new_status": "completed",
        "total_groups": 1,
        "approved_groups": [GROUP],
        "rejected_groups": [],
        "notes": "",
    }
    details.update(overrides)
    return event("group_review_completed", **details)


def reopening_event(**overrides):
    details = {
        "administrator_name": ADMIN,
        "previous_status": "completed",
        "new_status": "in_progress",
        "total_groups": 1,
        "reopen_reason": "Access requirements changed",
        "notes": "",
    }
    details.update(overrides)
    return event("group_review_reopened", **details)


class TestGroupApprovalIntegrity(TestCase):
    """Verify rejection of corrupt data without touching real audit storage."""

    def setUp(self):
        self.audit_events = []
        read_patch = patch.object(
            approval,
            "load_audit_events",
            side_effect=lambda: deepcopy(self.audit_events),
        )
        write_patch = patch.object(
            approval,
            "record_audit_event",
            side_effect=self.capture_audit_event,
        )
        self.read_audit = read_patch.start()
        self.addCleanup(read_patch.stop)
        self.write_audit = write_patch.start()
        self.addCleanup(write_patch.stop)

    def capture_audit_event(self, event_type, *, employee_email, details):
        self.audit_events.append(
            {
                "event_type": event_type,
                "employee_email": employee_email,
                "details": deepcopy(details),
            }
        )

    def create_review(self, result=None):
        if result is None:
            result = recommendations()
        return approval.create_group_approval_review(
            onboarding_id=ONBOARDING_ID,
            employee_email=EMPLOYEE,
            recommendations=result,
        )

    def start_review(self):
        return approval.start_group_approval_review(
            onboarding_id=ONBOARDING_ID,
            employee_email=EMPLOYEE,
            recommendations=recommendations(),
            administrator_name=ADMIN,
        )

    def restore_review(self):
        return approval.restore_group_approval_review(
            onboarding_id=ONBOARDING_ID,
        )

    def assert_restore_rejected(self, events, message):
        self.audit_events[:] = deepcopy(events)
        before = deepcopy(self.audit_events)
        self.write_audit.reset_mock()
        with self.assertRaisesRegex(approval.GroupApprovalError, escape(message)):
            self.restore_review()
        self.write_audit.assert_not_called()
        self.assertEqual(self.audit_events, before)

    def test_rejects_unsupported_recommendation_policy(self):
        with self.assertRaisesRegex(
            approval.GroupApprovalError, "Unsupported group policy:"
        ):
            self.create_review(recommendations(policy="unsupported"))
        self.write_audit.assert_not_called()
        self.assertEqual(self.audit_events, [])

    def test_rejects_empty_recommended_group_email(self):
        for email in ("", "   "):
            with self.subTest(email=email):
                with self.assertRaisesRegex(
                    approval.GroupApprovalError, "Group email cannot be empty"
                ):
                    self.create_review(recommendations(email=email))
        self.write_audit.assert_not_called()
        self.assertEqual(self.audit_events, [])

    def test_start_rejects_malformed_audit_history(self):
        bad_creation = creation_event()
        bad_creation["details"] = None
        cases = (
            (None, "Invalid audit event structure"),
            (bad_creation, "Invalid group review creation audit event"),
        )
        for malformed, message in cases:
            with self.subTest(malformed=malformed):
                self.audit_events[:] = [malformed]
                before = deepcopy(self.audit_events)
                with self.assertRaisesRegex(
                    approval.GroupApprovalError, escape(message)
                ):
                    self.start_review()
                self.write_audit.assert_not_called()
                self.assertEqual(self.audit_events, before)

    def test_restore_requires_onboarding_id(self):
        with self.assertRaisesRegex(
            approval.GroupApprovalError, "Onboarding ID is required"
        ):
            approval.restore_group_approval_review(onboarding_id="  ")
        self.read_audit.assert_not_called()
        self.write_audit.assert_not_called()

    def test_restore_rejects_malformed_audit_event_structure(self):
        for malformed in (None, [], "invalid event"):
            with self.subTest(malformed=malformed):
                self.assert_restore_rejected(
                    [creation_event(), malformed],
                    "Invalid audit event structure",
                )

    def test_restore_rejects_invalid_group_event_details(self):
        factories = (
            creation_event,
            decision_event,
            completion_event,
            reopening_event,
            lambda: decision_event(event_type="group_decision_changed"),
        )
        for factory in factories:
            malformed = factory()
            event_type = malformed["event_type"]
            malformed["details"] = None
            with self.subTest(event_type=event_type):
                message = (
                    "Invalid group review creation audit event"
                    if event_type == "group_review_created"
                    else "Invalid group review audit event details"
                )
                self.assert_restore_rejected([creation_event(), malformed], message)

    def test_restore_rejects_duplicate_creation_events(self):
        self.assert_restore_rejected(
            [creation_event(), creation_event()],
            "Duplicate group review creation events",
        )

    def test_restore_rejects_events_before_creation(self):
        self.assert_restore_rejected(
            [decision_event(), creation_event()],
            "Group review events occurred before creation",
        )

    def test_restore_rejects_employee_identity_mismatch(self):
        factories = (decision_event, completion_event, reopening_event)
        for factory in factories:
            malformed = factory()
            malformed["employee_email"] = "someone-else@example.org"
            with self.subTest(event_type=malformed["event_type"]):
                self.assert_restore_rejected(
                    [creation_event(), malformed],
                    "Employee email mismatch in group review audit event",
                )

    def test_restore_rejects_invalid_creation_employee(self):
        for email in (None, 42, "", "   "):
            malformed = creation_event()
            malformed["employee_email"] = email
            with self.subTest(email=email):
                self.assert_restore_rejected(
                    [malformed], "Invalid employee email in group review audit event"
                )

    def test_restore_rejects_invalid_creation_metadata(self):
        cases = (
            ("new_status", "completed", "Invalid initial group review status"),
            ("groups", None, "Invalid group list in group review audit event"),
            ("groups", {}, "Invalid group list in group review audit event"),
            ("total_groups", 2, "Group count does not match the creation audit event"),
        )
        for field, value, message in cases:
            malformed = creation_event()
            malformed["details"][field] = value
            with self.subTest(field=field, value=value):
                self.assert_restore_rejected([malformed], message)

    def test_restore_rejects_non_dictionary_group_entry(self):
        malformed = creation_event()
        malformed["details"]["groups"] = [None]
        self.assert_restore_rejected(
            [malformed], "Invalid group entry in creation audit event"
        )

    def test_restore_rejects_invalid_saved_group_fields(self):
        cases = (
            ("group_email", None, "Invalid group email in creation audit event"),
            ("group_email", "  ", "Invalid group email in creation audit event"),
            ("group_name", 42, "Invalid group name in creation audit event"),
            ("reason", None, "Invalid group reason in creation audit event"),
            ("group_policy", "unknown", "Invalid group policy or decision"),
            ("decision", "unknown", "Invalid group policy or decision"),
            ("decision", None, "Invalid group policy or decision"),
            ("group_policy", GroupPolicy.INHERITED.value, "Non-actionable group"),
            ("group_policy", GroupPolicy.EXCLUDED.value, "Non-actionable group"),
            ("decision", "approved", "Creation audit event contains a non-initial decision"),
            ("decision", "deferred", "Creation audit event contains a non-initial decision"),
            ("group_email", GROUP.upper(), "Group email is not normalized"),
            ("group_email", f" {GROUP} ", "Group email is not normalized"),
        )
        for field, value, message in cases:
            malformed = creation_event()
            malformed["details"]["groups"][0][field] = value
            with self.subTest(field=field, value=value):
                self.assert_restore_rejected([malformed], message)

    def test_restore_rejects_duplicate_saved_group(self):
        malformed = creation_event()
        groups = malformed["details"]["groups"]
        groups.append(deepcopy(groups[0]))
        malformed["details"]["total_groups"] = 2
        self.assert_restore_rejected(
            [malformed], "Duplicate group in creation audit event"
        )

    def test_restore_rejects_invalid_initial_decision_fields(self):
        cases = (
            (decision_event(group_email=None), "Invalid group email in decision audit event"),
            (decision_event(group_email="unknown@example.org"), "Unknown group in decision audit event"),
            (decision_event(previous="invalid"), "Invalid decision in audit event"),
            (decision_event(new="invalid"), "Invalid decision in audit event"),
            (decision_event(new="not_reviewed"), "Cannot replay NOT_REVIEWED as a new decision"),
            (
                decision_event(event_type="group_decision_changed", change_reason="Review"),
                "Changed decision event has no previous decision",
            ),
        )
        for malformed, message in cases:
            with self.subTest(message=message):
                self.assert_restore_rejected([creation_event(), malformed], message)

    def test_restore_rejects_invalid_subsequent_decision_transitions(self):
        cases = (
            (
                decision_event(previous="approved", new="approved"),
                "Decision audit event does not change the decision",
            ),
            (
                decision_event(previous="approved", new="rejected"),
                "Initial decision event has an invalid previous state",
            ),
        )
        for malformed, message in cases:
            with self.subTest(message=message):
                self.assert_restore_rejected(
                    [creation_event(), decision_event(), malformed], message
                )

    def test_restore_rejects_decision_change_without_valid_reason(self):
        for reason in (None, 123, "", "   "):
            malformed = decision_event(
                previous="approved",
                new="rejected",
                event_type="group_decision_changed",
                change_reason=reason,
            )
            with self.subTest(reason=reason):
                self.assert_restore_rejected(
                    [creation_event(), decision_event(), malformed],
                    "Decision change audit event requires a reason",
                )

    def test_restore_rejects_repeated_completion(self):
        self.assert_restore_rejected(
            [creation_event(), decision_event(), completion_event(), completion_event()],
            "Review completion event has an invalid current status",
        )

    def test_restore_rejects_invalid_completion_metadata(self):
        cases = (
            ({"previous_status": "completed"}, "Invalid completion status transition"),
            ({"new_status": "in_progress"}, "Invalid completion status transition"),
            ({"total_groups": 2}, "Invalid group count in completion audit event"),
            ({"approved_groups": []}, "Completion audit event does not match group decisions"),
            (
                {"rejected_groups": ["unrelated@example.org"]},
                "Completion audit event does not match group decisions",
            ),
        )
        for overrides, message in cases:
            with self.subTest(overrides=overrides):
                self.assert_restore_rejected(
                    [creation_event(), decision_event(), completion_event(**overrides)],
                    message,
                )

    def test_restore_rejects_invalid_reopening_metadata(self):
        cases = (
            ({"previous_status": "in_progress"}, "Invalid reopening status transition"),
            ({"new_status": "completed"}, "Invalid reopening status transition"),
            ({"total_groups": 0}, "Invalid group count in reopening audit event"),
            ({"reopen_reason": None}, "Reopening audit event requires a reason"),
            ({"reopen_reason": 42}, "Reopening audit event requires a reason"),
            ({"reopen_reason": ""}, "Reopening audit event requires a reason"),
            ({"reopen_reason": "   "}, "Reopening audit event requires a reason"),
        )
        for overrides, message in cases:
            with self.subTest(overrides=overrides):
                self.assert_restore_rejected(
                    [
                        creation_event(),
                        decision_event(),
                        completion_event(),
                        reopening_event(**overrides),
                    ],
                    message,
                )

    def test_invalid_live_decisions_do_not_write_or_change_state(self):
        cases = (
            ("invalid", "Invalid group decision"),
            (approval.GroupDecision.NOT_REVIEWED, "NOT_REVIEWED cannot be selected"),
        )
        review = self.create_review()
        for decision, message in cases:
            with self.subTest(decision=decision):
                before = deepcopy(review)
                with self.assertRaisesRegex(approval.GroupApprovalError, escape(message)):
                    approval.record_group_decision(
                        review,
                        group_email=GROUP,
                        decision=decision,
                        administrator_name=ADMIN,
                    )
                self.assertEqual(review, before)
                self.write_audit.assert_not_called()
                self.assertEqual(self.audit_events, [])

    def test_duplicate_live_decision_does_not_write_or_change_state(self):
        review = self.start_review()
        approval.record_group_decision(
            review,
            group_email=GROUP,
            decision=approval.GroupDecision.APPROVED,
            administrator_name=ADMIN,
        )
        before = deepcopy(review)
        before_events = deepcopy(self.audit_events)
        self.write_audit.reset_mock()
        with self.assertRaisesRegex(
            approval.GroupApprovalError, "The group already has this decision"
        ):
            approval.record_group_decision(
                review,
                group_email=GROUP,
                decision="approved",
                administrator_name=ADMIN,
                change_reason="Duplicate decision",
            )
        self.assertEqual(review, before)
        self.assertEqual(self.audit_events, before_events)
        self.write_audit.assert_not_called()

    def test_valid_lifecycle_restores_without_writing_or_mutating_history(self):
        review = self.start_review()
        approval.record_group_decision(
            review,
            group_email=GROUP,
            decision=approval.GroupDecision.APPROVED,
            administrator_name=ADMIN,
        )
        approval.complete_group_approval_review(review, administrator_name=ADMIN)
        approval.reopen_group_approval_review(
            review, administrator_name=ADMIN, reopen_reason="Review access again"
        )
        approval.record_group_decision(
            review,
            group_email=GROUP,
            decision=approval.GroupDecision.REJECTED,
            administrator_name=ADMIN,
            change_reason="Access no longer required",
        )
        approval.complete_group_approval_review(review, administrator_name=ADMIN)
        expected_events = deepcopy(self.audit_events)
        self.write_audit.reset_mock()

        restored = self.restore_review()

        self.assertIsNot(restored, review)
        self.assertEqual(restored, review)
        self.assertIs(restored.status, approval.GroupReviewStatus.COMPLETED)
        self.assertIs(restored.groups[GROUP].decision, approval.GroupDecision.REJECTED)
        self.assertEqual(self.audit_events, expected_events)
        self.write_audit.assert_not_called()
