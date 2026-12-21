"""Exercise input retries and the pre-directory new-employee validation gate."""

from contextlib import redirect_stdout
from datetime import date
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from src import console
from src.employee import Employee


class TestConsoleEmployeeSecurity(TestCase):
    def test_invalid_fields_reprompt_without_echoing_raw_text(self):
        output = StringIO()
        answers = [
            "123", "李", "José",
            "Ángel\u202e", "Ángel",
            "Muñoz",
            "Teacher\x1b[31m", "Teacher",
            "Education",
            "Primary",
            "Music\nOther", "Music, Arte",
            "Campus",
            "Supervisor",
            "bad email", "a..b@example.org", "jose+it@example.org",
            "20270111", "2027-W01-1", "2027-01-11",
            ",,,", "7",
        ]
        with (
            patch("builtins.input", side_effect=answers) as prompt,
            redirect_stdout(output),
        ):
            employee = console.collect_employee_information()
        self.assertEqual(prompt.call_count, len(answers))
        self.assertEqual(employee.full_name, "José Ángel Muñoz")
        self.assertEqual(employee.job_title, "Teacher")
        self.assertEqual(employee.additional_programs, ["Music", "Arte"])
        self.assertEqual(employee.personal_email, "jose+it@example.org")
        self.assertEqual(employee.start_date, date(2027, 1, 11))
        self.assertEqual(employee.device_needs, [])
        self.assertNotIn("\x1b", output.getvalue())
        self.assertNotIn("\u202e", output.getvalue())

    def test_invalid_employee_is_blocked_before_directory_audit_or_storage(self):
        employee = Employee(
            first_name="Alex",
            last_name="Example",
            job_title="Teacher",
            program="Example",
            location="Test Campus",
            supervisor="Test Supervisor",
            start_date=date(2027, 1, 11),
            personal_email="not-an-email",
        )
        output = StringIO()
        with (
            patch.object(console, "collect_employee_information", return_value=employee),
            patch.object(console, "get_existing_usernames") as local,
            patch.object(console, "get_workspace_usernames") as users,
            patch.object(console, "get_workspace_group_usernames") as groups,
            patch.object(console, "record_audit_event") as audit,
            patch.object(console, "create_checklist") as checklist,
            patch.object(console, "save_onboarding_record") as history,
            redirect_stdout(output),
        ):
            console.create_new_onboarding()
        for operation in (local, users, groups, audit, checklist, history):
            operation.assert_not_called()
        self.assertIn("No onboarding was created.", output.getvalue())
