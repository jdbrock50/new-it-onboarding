"""Final regression checks for local audit, progress, and alert integrity."""

from copy import deepcopy
from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src import audit, local_storage, overdue_alerts, task_progress
from src.audit_filters import filter_audit_events
from src.onboarding import OnboardingTask
from src.progress_dashboard import build_progress_dashboard


class TestAuditReadIntegrity(TestCase):
    """Read fictional audit records without modifying the audit file."""

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.path = self.directory / "onboarding_audit.jsonl"

        for name, value in (
            ("DATA_DIR", self.directory),
            ("AUDIT_FILE", self.path),
        ):
            patcher = patch.object(audit, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_blank_audit_lines_do_not_remove_or_reorder_valid_events(self):
        events = [
            {
                "timestamp": "2027-02-14T12:00:00+00:00",
                "event_type": "fictional_created",
                "employee_email": "example@example.org",
                "details": {"program": "Español"},
            },
            {
                "timestamp": "2027-02-15T12:00:00+00:00",
                "event_type": "fictional_updated",
                "employee_email": "example@example.org",
                "details": {},
            },
        ]
        self.path.write_text(
            "\n \t\n"
            + json.dumps(events[0], ensure_ascii=False)
            + "\n\n"
            + json.dumps(events[1], ensure_ascii=False)
            + "\n\t  \n",
            encoding="utf-8",
        )
        before = self.path.read_bytes()

        self.assertEqual(audit.load_audit_events(), events)
        self.assertEqual(self.path.read_bytes(), before)

    def test_invalid_json_does_not_return_a_partial_audit_history(self):
        """A corrupt line must not quietly turn a partial log into success."""
        self.path.write_text(
            '{"event_type": "fictional_created", "details": {}}\n'
            '{"event_type": broken-json}\n'
            '{"event_type": "fictional_updated", "details": {}}\n',
            encoding="utf-8",
        )
        before = self.path.read_bytes()

        with self.assertRaises(json.JSONDecodeError):
            audit.load_audit_events()

        self.assertEqual(self.path.read_bytes(), before)


class TestAuditDateIntegrity(TestCase):
    """Distinguish invalid calendar prefixes from valid dated events."""

    def test_invalid_calendar_dates_are_excluded_from_active_date_filters(self):
        events = [
            {"timestamp": "2027-02-15T12:00:00+00:00", "event_type": "valid-first"},
            {"timestamp": "2027-02-30T10:00:00+00:00", "event_type": "bad-day"},
            {"timestamp": "2027-13-01T10:00:00+00:00", "event_type": "bad-month"},
            {"timestamp": "0000-01-01T10:00:00+00:00", "event_type": "bad-year"},
            {"timestamp": "not-a-dateT10:00:00+00:00", "event_type": "bad-prefix"},
            {"timestamp": "2027-02-16T00:00:00+00:00", "event_type": "valid-last"},
        ]
        before = deepcopy(events)
        expected = [events[0], events[-1]]

        for bounds in (
            {"start_date": "2027-02-15"},
            {"end_date": "2027-02-16"},
            {"start_date": "2027-02-15", "end_date": "2027-02-16"},
        ):
            with self.subTest(bounds=bounds):
                self.assertEqual(filter_audit_events(events, **bounds), expected)

        self.assertEqual(filter_audit_events(events), events)
        self.assertEqual(events, before)


class TestTaskProgressWriteIntegrity(TestCase):
    """Verify rejected writes and atomic-replacement failures preserve data."""

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.path = self.directory / "task_progress.json"
        self.task = OnboardingTask("Accounts & Access", "Create fictional account")

    def test_empty_onboarding_id_is_rejected_without_creating_progress_file(self):
        for onboarding_id in ("", "   ", "\t\n"):
            with self.subTest(onboarding_id=onboarding_id):
                with self.assertRaisesRegex(ValueError, "onboarding_id is required"):
                    task_progress.set_task_completed(
                        onboarding_id, self.task, True, self.path
                    )
                self.assertFalse(self.path.exists())
                self.assertEqual(list(self.directory.iterdir()), [])

    def test_empty_onboarding_id_does_not_modify_existing_progress(self):
        task_progress.set_task_completed("stable-id", self.task, True, self.path)
        before = self.path.read_bytes()

        with self.assertRaisesRegex(ValueError, "onboarding_id is required"):
            task_progress.set_task_completed(" ", self.task, False, self.path)

        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.directory.iterdir()), [self.path])

    def test_temporary_file_creation_failure_preserves_original_progress(self):
        task_progress.set_task_completed("stable-id", self.task, True, self.path)
        before = self.path.read_bytes()

        with patch.object(
            local_storage.tempfile,
            "NamedTemporaryFile",
            side_effect=PermissionError("simulated temporary-file failure"),
        ) as create_temp:
            with self.assertRaisesRegex(PermissionError, "temporary-file failure"):
                task_progress.set_task_completed("stable-id", self.task, False, self.path)

        create_temp.assert_called_once()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.directory.iterdir()), [self.path])

    def test_failed_atomic_replacement_cleans_temp_and_preserves_progress(self):
        task_progress.set_task_completed("stable-id", self.task, True, self.path)
        before = self.path.read_bytes()
        observed = []

        def fail_replace(source, destination):
            source = Path(source)
            observed.append(source)
            self.assertTrue(source.is_file())
            self.assertEqual(Path(destination), self.path)
            data = json.loads(source.read_text(encoding="utf-8"))
            saved = data["stable-id"]["tasks"][task_progress.task_id(self.task)]
            self.assertIs(saved["completed"], False)
            raise PermissionError("simulated replacement failure")

        with patch.object(local_storage.os, "replace", side_effect=fail_replace):
            with self.assertRaisesRegex(PermissionError, "replacement failure"):
                task_progress.set_task_completed("stable-id", self.task, False, self.path)

        self.assertEqual(len(observed), 1)
        self.assertFalse(observed[0].exists())
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.directory.iterdir()), [self.path])

        # A subsequent valid write must still succeed.
        task_progress.set_task_completed("stable-id", self.task, False, self.path)
        restored = task_progress.apply_task_progress(
            "stable-id",
            [OnboardingTask("Accounts & Access", "Create fictional account")],
            self.path,
        )
        self.assertFalse(restored[0].completed)


class TestOverdueAlertIntegrity(TestCase):
    """Invalid dates stay isolated even when upstream progress rows are usable."""

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.progress_path = Path(directory.name) / "progress.json"
        self.today = date(2027, 2, 15)

    def make_record(self, onboarding_id):
        return {
            "first_name": "Fictional",
            "last_name": "Employee",
            "position": "Teacher",
            "program": "Sample Program",
            "location": "Sample Campus",
            "supervisor": "Example Supervisor",
            "start_date": "2027-02-12",
            "personal_email": "fictional@example.org",
            "shore_email": "fictional@example.org",
            "devices": "None",
            "status": "Pending",
            "onboarding_id": onboarding_id,
        }

    def make_mixed_records(self):
        missing = self.make_record("missing-date")
        del missing["start_date"]
        null = self.make_record("null-date")
        null["start_date"] = None
        malformed = self.make_record("invalid-date")
        malformed["start_date"] = "2027-02-30"
        valid = self.make_record("valid-date")
        return [missing, null, malformed, valid]

    def assert_mixed_report(self, result):
        self.assertEqual(result["total_alerts"], 1)
        self.assertEqual(
            [alert["onboarding_id"] for alert in result["alerts"]],
            ["valid-date"],
        )
        self.assertEqual(result["alerts"][0]["priority"], "High")
        self.assertEqual(result["alerts"][0]["days_overdue"], 3)
        self.assertEqual(
            result["counts"], {"Overdue": 1, "Due Today": 0, "Upcoming": 0}
        )
        self.assertEqual(
            result["priority_counts"],
            {"Critical": 0, "High": 1, "Medium": 0, "Low": 0},
        )
        self.assertEqual(
            [error["onboarding_id"] for error in result["errors"]],
            ["missing-date", "null-date", "invalid-date"],
        )
        for row, kind in zip(
            result["errors"], ("KeyError", "TypeError", "ValueError"), strict=True
        ):
            self.assertTrue(row["error"].startswith(f"{kind}:"), row["error"])
        self.assertFalse(self.progress_path.exists())

    def test_real_progress_dashboard_isolates_multiple_bad_dates(self):
        records = self.make_mixed_records()
        before = deepcopy(records)

        result = overdue_alerts.build_overdue_alerts(
            records, progress_path=self.progress_path, today=self.today
        )

        self.assert_mixed_report(result)
        self.assertEqual(records, before)

    def test_alert_builder_revalidates_dates_if_upstream_rows_have_no_errors(self):
        """Simulate a stale or independently supplied successful progress result.

        Normal progress generation rejects invalid dates earlier. The alert
        layer must still independently reject bad dates if it receives otherwise
        usable progress rows, while preserving a valid alert.
        """
        records = self.make_mixed_records()
        before = deepcopy(records)
        valid_records = [
            {**record, "start_date": "2027-02-12"} for record in records
        ]
        upstream = build_progress_dashboard(
            valid_records, progress_path=self.progress_path
        )
        self.assertTrue(all(row["error"] is None for row in upstream["rows"]))
        upstream_before = deepcopy(upstream)

        with patch.object(
            overdue_alerts, "build_progress_dashboard", return_value=upstream
        ) as build:
            result = overdue_alerts.build_overdue_alerts(
                records, progress_path=self.progress_path, today=self.today
            )

        build.assert_called_once_with(records, progress_path=self.progress_path)
        self.assert_mixed_report(result)
        self.assertEqual(records, before)
        self.assertEqual(upstream, upstream_before)
