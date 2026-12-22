"""Verify creation outcomes and safe operator feedback using actual local files."""

from contextlib import ExitStack, redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src import audit, checklist, console, history, local_storage
from src.employee import Employee


class TestConsolePersistenceSecurity(TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.output_dir = self.root / "output"
        for module, name, value in (
            (history, "HISTORY_FILE", self.root / "data" / "history.csv"),
            (audit, "AUDIT_FILE", self.root / "data" / "audit.jsonl"),
            (checklist, "OUTPUT_DIR", self.output_dir),
        ):
            stack.enter_context(patch.object(module, name, value))
        self.employee = Employee(
            first_name="Avery", last_name="Example", job_title="Teacher",
            program="Sample", location="Test Campus", supervisor="Test Supervisor",
            start_date=date(2027, 1, 10), personal_email="avery@example.org",
            device_needs=["Chromebook"],
        )
        self.output = stack.enter_context(redirect_stdout(StringIO()))
        stack.enter_context(patch.object(console, "get_workspace_usernames", return_value=set()))
        stack.enter_context(patch.object(console, "get_workspace_group_usernames", return_value=set()))
        stack.enter_context(patch.object(console, "display_group_recommendations"))
        stack.enter_context(patch.object(console, "collect_employee_information", return_value=self.employee))
        stack.enter_context(patch("builtins.input", return_value="yes"))

    def test_successful_creation_uses_one_identifier_across_stores(self):
        console.create_new_onboarding()
        _, authorization, success = audit.load_audit_events()
        record = history.load_onboarding_history()[0]
        identifier = record["onboarding_id"]
        self.assertEqual(authorization["details"]["onboarding_id"], identifier)
        self.assertEqual(success["details"]["onboarding_id"], identifier)
        self.assertEqual(success["event_type"], "onboarding_created")
        self.assertTrue((self.output_dir / checklist.checklist_filename(identifier)).exists())
        self.assertIn("Onboarding created successfully.", self.output.getvalue())

    def test_history_failure_preserves_existing_records_and_correlates_failure(self):
        history.save_onboarding_record(self.employee, onboarding_id="existing")
        before = history.HISTORY_FILE.read_bytes()
        real_replace = local_storage.os.replace

        def fail_history(source, destination):
            if destination == history.HISTORY_FILE:
                raise OSError("Test storage failure")
            return real_replace(source, destination)

        with patch.object(local_storage.os, "replace", side_effect=fail_history):
            console.create_new_onboarding()
        _, authorization, failed = audit.load_audit_events()
        identifier = authorization["details"]["onboarding_id"]
        self.assertEqual(failed["event_type"], "onboarding_creation_failed")
        self.assertEqual(failed["details"]["onboarding_id"], identifier)
        self.assertEqual(failed["details"]["stage"], "history")
        self.assertEqual(history.HISTORY_FILE.read_bytes(), before)
        self.assertTrue((self.output_dir / checklist.checklist_filename(identifier)).exists())
        self.assertIn(identifier, self.output.getvalue())
        self.assertNotIn("Onboarding created successfully.", self.output.getvalue())

    def test_checklist_failure_does_not_create_history(self):
        with patch.object(console, "create_checklist", side_effect=OSError):
            console.create_new_onboarding()
        _, authorization, failed = audit.load_audit_events()
        self.assertEqual(failed["event_type"], "onboarding_creation_failed")
        self.assertEqual(failed["details"]["stage"], "checklist")
        self.assertEqual(failed["details"]["onboarding_id"], authorization["details"]["onboarding_id"])
        self.assertFalse(history.HISTORY_FILE.exists())
        self.assertNotIn("Onboarding created successfully.", self.output.getvalue())

    def test_missing_success_audit_does_not_claim_rollback_or_success(self):
        original = audit.record_audit_event

        def reject_outcome(event, **kwargs):
            if event == "onboarding_created":
                raise audit.AuditWriteError("Test failure")
            return original(event, **kwargs)

        with patch.object(console, "record_audit_event", side_effect=reject_outcome):
            console.create_new_onboarding()
        record = history.load_onboarding_history()[0]
        identifier = record["onboarding_id"]
        self.assertTrue((self.output_dir / checklist.checklist_filename(identifier)).exists())
        self.assertEqual([e["event_type"] for e in audit.load_audit_events()],
                         ["verification_completed", "onboarding_creation_authorized"])
        self.assertIn(identifier, self.output.getvalue())
        self.assertIn("review them manually", self.output.getvalue())
        self.assertNotIn("Onboarding created successfully.", self.output.getvalue())

    def test_malformed_local_history_blocks_identity_resolution_before_directory_lookup(self):
        history.HISTORY_FILE.parent.mkdir()
        history.HISTORY_FILE.write_bytes(b"first_name,status\nshort\n")
        before = history.HISTORY_FILE.read_bytes()
        with (
            patch.object(console, "get_workspace_usernames") as users,
            patch.object(console, "get_workspace_group_usernames") as groups,
        ):
            console.create_new_onboarding()
        users.assert_not_called()
        groups.assert_not_called()
        self.assertEqual(history.HISTORY_FILE.read_bytes(), before)
        self.assertFalse(audit.AUDIT_FILE.exists())
        self.assertFalse(self.output_dir.exists())
        self.assertIn("Review local history before retrying.", self.output.getvalue())

    def test_reused_creation_id_cannot_overwrite_an_existing_checklist(self):
        identifier = "previous-record"
        previous = checklist.create_checklist(self.employee, [], onboarding_id=identifier)
        prior = previous.read_bytes()
        with patch.object(console, "uuid4", return_value=identifier):
            console.create_new_onboarding()
        self.assertEqual(previous.read_bytes(), prior)
        self.assertFalse(history.HISTORY_FILE.exists())
        failed = audit.load_audit_events()[-1]
        self.assertEqual(failed["event_type"], "onboarding_creation_failed")
        self.assertEqual(failed["details"]["stage"], "checklist")
        self.assertEqual(failed["details"]["error_type"], "FileExistsError")
        self.assertNotIn("Onboarding created successfully.", self.output.getvalue())
