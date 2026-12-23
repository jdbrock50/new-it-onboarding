"""Exercise status lifecycle, persisted state and audit failure boundaries."""

import csv
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID

from src import audit, history, local_storage, task_progress
from src.employee import Employee, employee_from_history
from src.onboarding import OnboardingTask, generate_onboarding_tasks


class TestStatusSecurity(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        for module, name, value in (
            (audit, "DATA_DIR", self.directory),
            (audit, "AUDIT_FILE", self.directory / "audit.jsonl"),
            (history, "DATA_DIR", self.directory),
            (history, "HISTORY_FILE", self.directory / "history.csv"),
            (task_progress, "PROGRESS_FILE", self.directory / "progress.json"),
        ):
            patcher = patch.object(module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.record = self.add_employee("Taylor")

    def add_employee(self, name):
        employee = Employee(
            first_name=name, last_name="Example", job_title="Teacher",
            program="Demo", location="Test Site", supervisor="Test Supervisor",
            start_date=date(2026, 12, 21), personal_email="test@example.org",
            device_needs=["Windows"],
        )
        history.save_onboarding_record(employee)
        return history.load_onboarding_history()[-1]

    def change(self, record, status, admin="Test Admin", reason="Verified locally"):
        return history.update_onboarding_status(
            record, status, administrator_name=admin, change_reason=reason
        )

    def required_tasks(self, record):
        return [
            task for task in generate_onboarding_tasks(
                employee_from_history(record), shore_email=record["shore_email"]
            ) if task.required
        ]

    def test_transition_matrix(self):
        allowed = {
            ("Pending", "In Progress"), ("Pending", "Cancelled"),
            ("In Progress", "Completed"), ("In Progress", "Cancelled"),
            ("Completed", "In Progress"), ("Cancelled", "Pending"),
        }
        states = ("Pending", "In Progress", "Completed", "Cancelled")
        for current in states:
            for new in states:
                with self.subTest(current=current, new=new):
                    if (current, new) in allowed:
                        history.validate_status_transition(current, new)
                    else:
                        with self.assertRaises(history.StatusPolicyError):
                            history.validate_status_transition(current, new)
        for current, new in ((None, "Pending"), ("Pending", []), ("Unknown", "Pending"), ("Pending", "Unknown")):
            with self.subTest(current=current, new=new):
                with self.assertRaises(history.StatusPolicyError):
                    history.validate_status_transition(current, new)

    def test_audit_authorization_precedes_write_and_outcome_follows(self):
        other = self.add_employee("Morgan")
        original_write = history.write_onboarding_history

        def checked_write(records):
            self.assertEqual(history.load_onboarding_history(), [self.record, other])
            events = audit.load_audit_events()
            self.assertEqual([event["event_type"] for event in events], ["onboarding_status_change_authorized"])
            return original_write(records)

        with patch.object(history, "write_onboarding_history", side_effect=checked_write):
            updated = self.change(self.record, "In Progress", "  Test Admin ", "  Work begun ")
        self.assertEqual(history.load_onboarding_history(), [updated, other])
        self.assertEqual(updated, {**self.record, "status": "In Progress", "updated_at": updated["updated_at"]})
        authorized, outcome = audit.load_audit_events()
        self.assertEqual(outcome["event_type"], "onboarding_status_changed")
        details = authorized["details"]
        UUID(details["change_id"])
        self.assertEqual(details, {
            "change_id": details["change_id"], "onboarding_id": self.record["onboarding_id"],
            "previous_status": "Pending", "new_status": "In Progress",
            "previous_updated_at": self.record["updated_at"], "administrator_name": "Test Admin",
            "change_reason": "Work begun",
        })
        self.assertEqual(outcome["employee_email"], self.record["shore_email"])
        self.assertEqual(outcome["details"], {**details, "updated_at": updated["updated_at"]})

    def test_completion_requires_actual_required_progress_and_can_reopen(self):
        active = self.change(self.record, "In Progress")
        tasks = self.required_tasks(active)
        for task in tasks[:-1]:
            task_progress.set_task_completed(active["onboarding_id"], task, True)
        original = history.HISTORY_FILE.read_bytes()
        before = audit.load_audit_events()
        with self.assertRaisesRegex(history.StatusPolicyError, "Complete all required"):
            self.change(active, "Completed")
        self.assertEqual(history.HISTORY_FILE.read_bytes(), original)
        self.assertEqual(audit.load_audit_events(), before)
        task_progress.set_task_completed(active["onboarding_id"], tasks[-1], True)
        completed = self.change(active, "Completed")
        events = audit.load_audit_events()
        self.assertEqual(events[-1]["details"]["required_tasks_completed"], len(tasks))
        self.assertEqual(completed["status"], "Completed")
        progress_before = task_progress.PROGRESS_FILE.read_bytes()
        reopened = self.change(completed, "In Progress")
        self.assertEqual(reopened["status"], "In Progress")
        self.assertEqual(task_progress.PROGRESS_FILE.read_bytes(), progress_before)

    def test_optional_task_does_not_block_completion(self):
        active = self.change(self.record, "In Progress")
        required = OnboardingTask("Test", "Required")
        optional = OnboardingTask("Test", "Optional", required=False)
        task_progress.set_task_completed(active["onboarding_id"], required, True)
        with patch.object(history, "generate_onboarding_tasks", return_value=[required, optional]):
            self.assertEqual(self.change(active, "Completed")["status"], "Completed")
        self.assertFalse(optional.completed)

    def test_empty_or_unreadable_progress_blocks_completion(self):
        active = self.change(self.record, "In Progress")
        original = history.HISTORY_FILE.read_bytes()
        before = audit.load_audit_events()
        with patch.object(history, "generate_onboarding_tasks", return_value=[]):
            with self.assertRaises(history.StatusPolicyError):
                self.change(active, "Completed")
        task_progress.PROGRESS_FILE.write_text("not-json", encoding="utf-8")
        with self.assertRaisesRegex(history.StatusPolicyError, "Unable to verify"):
            self.change(active, "Completed")
        self.assertEqual(history.HISTORY_FILE.read_bytes(), original)
        self.assertEqual(audit.load_audit_events(), before)

    def test_cancel_and_reactivate_preserve_progress(self):
        task = self.required_tasks(self.record)[0]
        task_progress.set_task_completed(self.record["onboarding_id"], task, True)
        original = task_progress.PROGRESS_FILE.read_bytes()
        cancelled = self.change(self.record, "Cancelled")
        reactivated = self.change(cancelled, "Pending")
        self.assertEqual(reactivated["status"], "Pending")
        self.assertEqual(task_progress.PROGRESS_FILE.read_bytes(), original)

    def test_reordered_rows_update_only_the_selected_identity(self):
        other = self.add_employee("Morgan")
        history.write_onboarding_history([other, self.record])
        updated = self.change(self.record, "In Progress")
        self.assertEqual(history.load_onboarding_history(), [other, updated])

    def test_stale_missing_and_ambiguous_ids_are_not_modified(self):
        for records in (
            [{**self.record, "position": "Changed"}],
            [{**self.record, "onboarding_id": "different"}],
            [self.record, {**self.record, "onboarding_id": " " + self.record["onboarding_id"]}],
        ):
            with self.subTest(records=records):
                history.write_onboarding_history(records)
                before = history.HISTORY_FILE.read_bytes()
                with self.assertRaisesRegex(history.StatusPolicyError, "missing, ambiguous, or changed"):
                    self.change(self.record, "In Progress")
                self.assertEqual(history.HISTORY_FILE.read_bytes(), before)
                self.assertEqual(audit.load_audit_events(), [])

    def test_invalid_attributes_identity_and_legacy_schema_are_rejected(self):
        original = history.HISTORY_FILE.read_bytes()
        for record, admin, reason in (
            (None, "Admin", "Reason"),
            (self.record, "", "Reason"),
            (self.record, "Admin", "bad\nreason"),
            ({**self.record, "onboarding_id": ""}, "Admin", "Reason"),
        ):
            with self.subTest(record=record, admin=admin, reason=reason):
                with self.assertRaises(history.StatusPolicyError):
                    self.change(record, "In Progress", admin, reason)
                self.assertEqual(history.HISTORY_FILE.read_bytes(), original)
        for email in ("not-an-email", "abuse@shorecollaborative.org", "test@example.org"):
            bad = {**self.record, "shore_email": email}
            history.write_onboarding_history([bad])
            before = history.HISTORY_FILE.read_bytes()
            with self.assertRaisesRegex(history.StatusPolicyError, "invalid Shore"):
                self.change(bad, "In Progress")
            self.assertEqual(history.HISTORY_FILE.read_bytes(), before)
        with history.HISTORY_FILE.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=["onboarding_id", "status"])
            writer.writeheader()
            writer.writerow({"onboarding_id": self.record["onboarding_id"], "status": "Pending"})
        legacy = history.load_onboarding_history()[0]
        before = history.HISTORY_FILE.read_bytes()
        with self.assertRaisesRegex(history.StatusPolicyError, "schema"):
            self.change(legacy, "In Progress")
        self.assertEqual(history.HISTORY_FILE.read_bytes(), before)
        self.assertEqual(audit.load_audit_events(), [])

    def test_malformed_rows_do_not_trigger_history_repair(self):
        for content in (
            ",".join(history.FIELDNAMES) + "\nshort,row\n",
            ",".join(history.FIELDNAMES) + "\n" + ",".join(["value"] * (len(history.FIELDNAMES) + 1)) + "\n",
            ",".join(history.FIELDNAMES + ["status"]) + "\n",
        ):
            with self.subTest(content=content):
                history.HISTORY_FILE.write_text(content, encoding="utf-8")
                before = history.HISTORY_FILE.read_bytes()
                with self.assertRaisesRegex(history.StatusPolicyError, "schema"):
                    self.change(self.record, "In Progress")
                self.assertEqual(history.HISTORY_FILE.read_bytes(), before)
                self.assertEqual(audit.load_audit_events(), [])

    def test_authorization_failure_prevents_history_write(self):
        before = history.HISTORY_FILE.read_bytes()
        with (
            patch.object(history, "record_audit_event", side_effect=audit.AuditWriteError),
            patch.object(history, "write_onboarding_history") as writer,
        ):
            with self.assertRaises(audit.AuditWriteError):
                self.change(self.record, "In Progress")
        writer.assert_not_called()
        self.assertEqual(history.HISTORY_FILE.read_bytes(), before)

    def test_replace_failure_preserves_history_and_records_failure(self):
        before = history.HISTORY_FILE.read_bytes()
        real_replace = local_storage.os.replace

        def fail_history_only(source, destination):
            if destination == history.HISTORY_FILE:
                raise OSError("Fictional failure")
            return real_replace(source, destination)

        with patch.object(local_storage.os, "replace", side_effect=fail_history_only):
            with self.assertRaises(history.StatusWriteError):
                self.change(self.record, "In Progress")
        self.assertEqual(history.HISTORY_FILE.read_bytes(), before)
        self.assertEqual(list(self.directory.glob("*.tmp")), [])
        authorized, failed = audit.load_audit_events()
        self.assertEqual(failed["event_type"], "onboarding_status_change_failed")
        self.assertEqual(failed["details"], {**authorized["details"], "error_type": "OSError"})

    def test_failed_history_and_failed_failure_audit_are_distinguished(self):
        original = history.HISTORY_FILE.read_bytes()
        with (
            patch.object(history, "write_onboarding_history", side_effect=OSError),
            patch.object(history, "record_audit_event", side_effect=[None, audit.AuditWriteError]),
        ):
            with self.assertRaisesRegex(history.StatusWriteError, "failure audit"):
                self.change(self.record, "In Progress")
        self.assertEqual(history.HISTORY_FILE.read_bytes(), original)

    def test_failed_outcome_audit_is_not_reported_as_rolled_back(self):
        def audit_once(event_type, **kwargs):
            if event_type == "onboarding_status_changed":
                raise audit.AuditWriteError
            return audit.record_audit_event(event_type, **kwargs)

        with patch.object(history, "record_audit_event", side_effect=audit_once):
            with self.assertRaises(history.StatusOutcomeAuditError):
                self.change(self.record, "In Progress")
        self.assertEqual(history.load_onboarding_history()[0]["status"], "In Progress")
        self.assertEqual([event["event_type"] for event in audit.load_audit_events()], ["onboarding_status_change_authorized"])

    def test_failed_temporary_file_creation_does_not_modify_history(self):
        before = history.HISTORY_FILE.read_bytes()
        create_temporary = local_storage.tempfile.NamedTemporaryFile

        def fail_history_only(*args, **kwargs):
            if kwargs.get("prefix") == f".{history.HISTORY_FILE.name}.":
                raise OSError("Fictional failure")
            return create_temporary(*args, **kwargs)

        with patch.object(local_storage.tempfile, "NamedTemporaryFile", side_effect=fail_history_only):
            with self.assertRaises(history.StatusWriteError):
                self.change(self.record, "In Progress")
        self.assertEqual(history.HISTORY_FILE.read_bytes(), before)
