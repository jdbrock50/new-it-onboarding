"""Fail closed before displaying or changing an ambiguous group review."""

from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from src import console


class TestConsoleGroupApprovalSecurity(TestCase):
    def setUp(self):
        self.record = {
            "first_name": "Taylor", "last_name": "Example", "onboarding_id": "test-id",
            "shore_email": "texample@example.org", "status": "Pending",
        }

    def test_duplicate_id_is_blocked_before_audit_lookup(self):
        duplicate = {**self.record, "onboarding_id": " test-id ", "shore_email": "other@example.org"}
        output = StringIO()
        with (
            patch.object(console, "load_onboarding_history", return_value=[self.record, duplicate]),
            patch.object(console, "employee_from_history"),
            patch.object(console, "display_group_recommendations"),
            patch.object(console, "restore_group_approval_review") as restore,
            patch.object(console, "start_group_approval_review") as start,
            patch("builtins.input", side_effect=["1"]),
            redirect_stdout(output),
        ):
            console.review_group_recommendations()
        restore.assert_not_called()
        start.assert_not_called()
        self.assertIn("onboarding ID is ambiguous", output.getvalue())

    def test_missing_restored_employee_identity_blocks_decision_display(self):
        review = SimpleNamespace(onboarding_id="test-id")
        output = StringIO()
        with (
            patch.object(console, "load_onboarding_history", return_value=[self.record]),
            patch.object(console, "employee_from_history"),
            patch.object(console, "display_group_recommendations"),
            patch.object(console, "restore_group_approval_review", return_value=review),
            patch.object(console, "record_group_decision") as decision,
            patch("builtins.input", side_effect=["1"]),
            redirect_stdout(output),
        ):
            console.review_group_recommendations()
        decision.assert_not_called()
        self.assertIn("Employee identity mismatch", output.getvalue())
        self.assertIn("Group decisions are hidden", output.getvalue())
