"""Verify the operator sees truthful messages for auditable state changes."""

import csv
from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from src import audit, console, history
from src.onboarding import OnboardingTask


class TestConsoleStatusSecurity(TestCase):
    def setUp(self):
        self.record = {
            "first_name": "Taylor", "last_name": "Example", "middle_name": "",
            "position": "Teacher", "program": "Demo", "location": "Site",
            "supervisor": "Supervisor", "start_date": "2026-12-21",
            "personal_email": "test@example.org", "shore_email": "texample@shorecollaborative.org",
            "devices": "Windows", "status": "Pending", "onboarding_id": "test-id",
            "created_at": "2026-12-21", "updated_at": "2026-12-21",
        }

    def run_flow(self, function, responses):
        output = StringIO()
        with patch("builtins.input", side_effect=responses), redirect_stdout(output):
            function()
        return output.getvalue()

    def test_history_read_failure_does_not_request_changes(self):
        for error in (OSError, csv.Error, ValueError):
            with self.subTest(error=error):
                with (
                    patch.object(console, "load_onboarding_history", side_effect=error),
                    patch.object(console, "update_onboarding_status") as update,
                ):
                    output = self.run_flow(console.update_status, [])
                self.assertIn("Unable to read onboarding history", output)
                update.assert_not_called()

    def test_noop_and_invalid_transition_do_not_write(self):
        for choice in ("1", "3"):
            with self.subTest(choice=choice):
                with (
                    patch.object(console, "load_onboarding_history", return_value=[self.record]),
                    patch.object(console, "update_onboarding_status") as update,
                ):
                    output = self.run_flow(console.update_status, ["1", choice])
                self.assertIn("No status change was made", output)
                update.assert_not_called()

    def test_status_failure_boundaries_have_distinct_messages(self):
        cases = (
            (audit.AuditWriteError(), "authorization could not be audited"),
            (history.StatusWriteError(), "Unable to save status change"),
            (history.StatusOutcomeAuditError(), "Status was saved, but the outcome audit"),
            (history.StatusPolicyError("Fictional policy rejection"), "Fictional policy rejection"),
        )
        for error, message in cases:
            with self.subTest(error=type(error)):
                with (
                    patch.object(console, "load_onboarding_history", return_value=[self.record]),
                    patch.object(console, "update_onboarding_status", side_effect=error),
                ):
                    output = self.run_flow(console.update_status, ["1", "2", "y", "Admin", "Reason"])
                self.assertIn(message, output)
                self.assertNotIn("updated successfully", output)

    def test_terminal_or_unknown_status_blocks_task_changes(self):
        for status in ("Completed", "Cancelled", "Unknown"):
            with self.subTest(status=status):
                with (
                    patch.object(console, "load_onboarding_history", return_value=[{**self.record, "status": status}]),
                    patch.object(console, "set_task_completed") as save,
                    patch.object(console, "_record_required_audit_event") as record_audit,
                ):
                    output = self.run_flow(console.manage_onboarding_checklist, ["1"])
                self.assertIn("Checklist changes require a Pending or In Progress", output)
                save.assert_not_called()
                record_audit.assert_not_called()

    def test_duplicate_identity_blocks_task_changes(self):
        duplicate = {**self.record, "onboarding_id": " test-id "}
        with (
            patch.object(console, "load_onboarding_history", return_value=[self.record, duplicate]),
            patch.object(console, "set_task_completed") as save,
            patch.object(console, "_record_required_audit_event") as record_audit,
        ):
            output = self.run_flow(console.manage_onboarding_checklist, ["1"])
        self.assertIn("onboarding ID is ambiguous", output)
        save.assert_not_called()
        record_audit.assert_not_called()

    def test_failed_task_outcome_audit_warns_that_progress_was_saved(self):
        task = OnboardingTask("Test", "Verify task")
        with (
            patch.object(console, "load_onboarding_history", return_value=[self.record]),
            patch.object(console, "generate_onboarding_tasks", return_value=[task]),
            patch.object(console, "apply_task_progress"),
            patch.object(console, "_record_required_audit_event", side_effect=[True, False]) as record_audit,
            patch.object(console, "set_task_completed") as save,
            patch.object(console, "create_checklist") as checklist,
        ):
            output = self.run_flow(console.manage_onboarding_checklist, ["1", "1", "y"])
        save.assert_called_once_with("test-id", task, True)
        self.assertTrue(task.completed)
        self.assertIn("Progress was saved, but the outcome audit", output)
        self.assertIn("text checklist was not regenerated", output)
        self.assertNotIn("Task marked complete.", output)
        checklist.assert_not_called()
        authorization, outcome = record_audit.call_args_list
        self.assertEqual(authorization.args[0], "task_progress_change_authorized")
        self.assertEqual(outcome.args[0], "task_progress_changed")
        self.assertEqual(authorization.kwargs, outcome.kwargs)
