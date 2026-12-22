"""Identity generation and CSV history integrity tests using fictional data."""

from datetime import UTC, date, datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src import audit, history
from src.config import GOOGLE_DOMAIN
from src.employee import Employee
from src.username import (
    generate_base_username,
    generate_middle_initial_username,
    resolve_username,
)


def make_employee(**overrides):
    """Return a fictional employee with Unicode names and metadata."""
    fields = {
        "first_name": "Éléna",
        "middle_name": "Ángela",
        "last_name": "O'Connor",
        "job_title": "Teacher",
        "program": "Sample Program",
        "location": "Sample Campus",
        "supervisor": "Sample Supervisor",
        "start_date": date(2027, 2, 15),
        "personal_email": "elena@example.org",
        "department": "Sample Department",
        "additional_programs": ["Programa Español", "Program, Two"],
        "device_needs": ["Chromebook", "iPhone"],
    }
    fields.update(overrides)
    return Employee(**fields)


class TestEmployeeIdentity(TestCase):
    """Exercise employee helpers directly rather than mocking the model."""

    def test_middle_initial_username_uses_normalized_parts(self):
        employee = make_employee()

        self.assertEqual(employee.username_with_middle_initial(), "eaoconnor")
        self.assertEqual(employee.proposed_username, "eoconnor")
        self.assertEqual(
            employee.proposed_shore_email, f"eoconnor@{GOOGLE_DOMAIN}"
        )

    def test_numbered_username_preserves_normalized_base(self):
        employee = make_employee()

        self.assertEqual(employee.username_with_number(12), "eoconnor12")
        self.assertEqual(employee.proposed_username, "eoconnor")

    def test_readable_employee_description_preserves_metadata(self):
        employee = make_employee()
        expected = (
            "Éléna Ángela O'Connor | Teacher | Sample Program | "
            "Sample Campus | Start: 2027-02-15 | Devices: Chromebook, iPhone"
        )

        self.assertEqual(str(employee), expected)
        self.assertNotIn(employee.personal_email, str(employee))

    def test_readable_description_handles_no_devices_and_no_middle_name(self):
        employee = make_employee(middle_name="", device_needs=[])

        self.assertEqual(
            str(employee),
            "Éléna O'Connor | Teacher | Sample Program | Sample Campus | "
            "Start: 2027-02-15 | Devices: None",
        )


class TestUsernameIntegrity(TestCase):
    """Test invalid normalized names and collision ordering."""

    def test_base_username_rejects_empty_normalized_first_name(self):
        for first_name in ("", "   ", "'-!"):
            with self.subTest(first_name=first_name):
                with self.assertRaisesRegex(ValueError, "First name"):
                    generate_base_username(first_name, "O'Connor")

    def test_base_username_rejects_empty_normalized_last_name(self):
        for last_name in ("", "   ", "'-!"):
            with self.subTest(last_name=last_name):
                with self.assertRaisesRegex(ValueError, "Last name"):
                    generate_base_username("Éléna", last_name)

    def test_unusable_middle_name_falls_back_to_normalized_base(self):
        for middle_name in ("", "   ", "'-!"):
            with self.subTest(middle_name=middle_name):
                self.assertEqual(
                    generate_middle_initial_username(
                        "Éléna", middle_name, "O'Connor"
                    ),
                    "eoconnor",
                )

    def test_unusable_middle_name_does_not_bypass_base_collision(self):
        reserved = {"EOConnor", "EOCONNOR1", "eoconnor3"}
        before = reserved.copy()

        result = resolve_username(
            "Éléna", "O'Connor", reserved, middle_name=" - "
        )

        self.assertEqual(result, "eoconnor2")
        self.assertEqual(reserved, before)

    def test_case_insensitive_collisions_skip_reserved_middle_and_suffix(self):
        reserved = {"EOConnor", "EAOCONNOR", "Eoconnor1", "eoconnor3"}
        before = reserved.copy()

        result = resolve_username(
            "Éléna", "O'Connor", reserved, middle_name="Ángela"
        )

        self.assertEqual(result, "eoconnor2")
        self.assertEqual(reserved, before)


class TestHistoryIntegrity(TestCase):
    """Use real temporary CSV files, never the application's data directory."""

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.data_dir = Path(directory.name) / "data"
        self.path = self.data_dir / "onboarding_history.csv"

        for name, value in (
            ("DATA_DIR", self.data_dir),
            ("HISTORY_FILE", self.path),
        ):
            patcher = patch.object(history, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        for name, value in (
            ("DATA_DIR", self.data_dir),
            ("AUDIT_FILE", self.data_dir / "audit.jsonl"),
        ):
            patcher = patch.object(audit, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_schema_repair_restores_missing_update_timestamp_only(self):
        """A missing update time is repaired without changing stable IDs."""
        history.write_onboarding_history(
            [
                {
                    "onboarding_id": "record-one",
                    "created_at": "2027-01-01T10:00:00+00:00",
                    "updated_at": "",
                    "first_name": "Éléna",
                    "status": "Pending",
                },
                {
                    "onboarding_id": "record-two",
                    "created_at": "2027-01-02T10:00:00+00:00",
                    "updated_at": "2027-01-03T14:30:00+00:00",
                    "first_name": "Alex",
                    "status": "Completed",
                },
            ]
        )
        expected = history.load_onboarding_history()
        expected[0]["updated_at"] = expected[0]["created_at"]

        history.ensure_current_schema()

        self.assertEqual(history.load_onboarding_history(), expected)
        repaired_bytes = self.path.read_bytes()

        # Reopening an already repaired file must not rewrite it.
        with patch.object(history, "write_onboarding_history") as write:
            history.ensure_current_schema()
        write.assert_not_called()
        self.assertEqual(self.path.read_bytes(), repaired_bytes)

    def test_username_lookup_ignores_empty_and_non_domain_addresses(self):
        """Only nonempty local parts in the configured domain are reserved."""
        domain = GOOGLE_DOMAIN
        rows = [
            {"shore_email": ""},
            {"shore_email": "   "},
            {"shore_email": f"@{domain}"},
            {"shore_email": "alex@example.org"},
            {"shore_email": f"foreign@{domain}.example.org"},
            {"shore_email": f"  EOConnor@{domain.upper()}  "},
            {"shore_email": f"eoconnor@{domain}"},
            {"shore_email": f"EAOCONNOR@{domain}"},
            {"shore_email": f"EOCONNOR1@{domain}"},
        ]

        history.write_onboarding_history(rows)
        before = self.path.read_bytes()

        reserved = history.get_existing_usernames()
        self.assertEqual(
            reserved, {"eoconnor", "eaoconnor", "eoconnor1"}
        )
        self.assertEqual(
            resolve_username("Éléna", "O'Connor", reserved, "Ángela"),
            "eoconnor2",
        )
        self.assertEqual(self.path.read_bytes(), before)

    def test_upcoming_hires_skip_invalid_dates_and_use_default_utc_date(self):
        """Default-date filtering is deterministic and does not edit history."""
        rows = [
            {"first_name": "Later", "start_date": "2027-02-20", "status": "Pending"},
            {"first_name": "Invalid", "start_date": "not-a-date"},
            {"first_name": "Missing"},
            {"first_name": "Impossible", "start_date": "2027-02-30"},
            {"first_name": "Past", "start_date": "2027-02-14", "status": "Pending"},
            {"first_name": "Today", "start_date": "2027-02-15", "status": "Pending"},
            {"first_name": "Cancelled", "start_date": "2027-02-16",
             "status": "Cancelled"},
            {"first_name": "Tomorrow", "start_date": "2027-02-16",
             "status": "In Progress"},
        ]
        history.write_onboarding_history(rows)
        before = self.path.read_bytes()

        with patch.object(history, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2027, 2, 15, 0, 5, tzinfo=UTC)
            upcoming = history.get_upcoming_hires()

        clock.now.assert_called_once_with(UTC)
        self.assertEqual(
            [record["first_name"] for record in upcoming],
            ["Today", "Tomorrow", "Later"],
        )
        self.assertEqual(
            upcoming, history.get_upcoming_hires(today=date(2027, 2, 15))
        )
        self.assertEqual(self.path.read_bytes(), before)

    def test_unicode_metadata_and_identity_survive_status_update(self):
        """Round-trip a real CSV and ensure only status and update time change."""
        employee = make_employee()
        created = "2027-01-01T12:00:00+00:00"
        updated = "2027-01-02T12:00:00+00:00"

        with patch.object(history, "current_timestamp", return_value=created):
            result = history.save_onboarding_record(
                employee,
                shore_email=f"eaoconnor@{GOOGLE_DOMAIN}",
                onboarding_id="stable-identity",
            )

        self.assertEqual(result, self.path)
        original = history.load_onboarding_history()[0]
        self.assertEqual(original["onboarding_id"], "stable-identity")
        self.assertEqual(original["first_name"], "Éléna")
        self.assertEqual(original["middle_name"], "Ángela")
        self.assertEqual(original["last_name"], "O'Connor")
        self.assertEqual(original["department"], "Sample Department")
        self.assertEqual(original["shore_email"], f"eaoconnor@{GOOGLE_DOMAIN}")
        self.assertEqual(
            json.loads(original["additional_programs"]),
            ["Programa Español", "Program, Two"],
        )
        self.assertEqual(original["created_at"], created)
        self.assertEqual(original["updated_at"], created)

        with patch.object(history, "current_timestamp", return_value=updated):
            result = history.update_onboarding_status(
                original, "In Progress", administrator_name="Test Admin",
                change_reason="Work started",
            )

        expected = {
            **original,
            "status": "In Progress",
            "updated_at": updated,
        }
        self.assertEqual(result, expected)
        self.assertEqual(history.load_onboarding_history(), [expected])
