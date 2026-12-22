"""Console history display, selection, reconstruction, and status workflow tests."""

from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date
from io import StringIO
from unittest import TestCase
from unittest.mock import call, patch

from src import console
from src.employee import Employee


RECORD_PROMPT = "Select employee number or C to cancel: "
STATUS_PROMPT = "Select new status: "
CANCEL_MESSAGE = "Status update cancelled."
SUCCESS_MESSAGE = "Onboarding status updated successfully."


def make_record(**overrides):
    """Represent a fictional CSV history row without touching the filesystem."""
    record = {
        "onboarding_id": "TEST-HISTORY-001",
        "first_name": "Alex",
        "middle_name": "Jordan",
        "last_name": "Morgan",
        "position": "Teacher",
        "department": "Education",
        "program": "Test Learning Program",
        "additional_programs": '["Outreach"]',
        "location": "Test Campus",
        "supervisor": "Test Supervisor",
        "start_date": "2027-01-11",
        "personal_email": "alex.personal@example.org",
        "shore_email": "alex@example.org",
        "devices": "Windows, iPad",
        "status": "Pending",
        "updated_at": "2026-12-18T15:00:00+00:00",
    }
    record.update(overrides)
    return record


class TestConsoleHistoryStatus(TestCase):
    """Exercise the real console while isolating persistence and directory APIs."""

    def setUp(self):
        self.operations = {}
        for name in (
            "get_pending_onboardings",
            "get_upcoming_hires",
            "load_onboarding_history",
            "update_onboarding_status",
        ):
            patcher = patch.object(
                console,
                name,
                side_effect=AssertionError(f"Unexpected history operation: {name}"),
            )
            self.operations[name] = patcher.start()
            self.addCleanup(patcher.stop)

        self.prohibited_operations = {}
        for name in (
            "get_workspace_usernames",
            "get_workspace_group_usernames",
            "save_onboarding_record",
            "record_audit_event",
            "create_checklist",
        ):
            patcher = patch.object(
                console,
                name,
                side_effect=AssertionError(f"Unexpected operation: {name}"),
            )
            self.prohibited_operations[name] = patcher.start()
            self.addCleanup(patcher.stop)

        self.records = [
            make_record(),
            make_record(
                onboarding_id="TEST-HISTORY-002",
                first_name="Riley",
                middle_name="",
                last_name="Chen",
                shore_email="riley@example.org",
                status="In Progress",
            ),
        ]
        self.history = self.operations["load_onboarding_history"]
        self.update = self.operations["update_onboarding_status"]

    def tearDown(self):
        for operation in self.prohibited_operations.values():
            operation.assert_not_called()

    def allow_history(self, records=None):
        """Allow a read of explicitly provided fictional records."""
        self.history.side_effect = None
        self.history.return_value = self.records if records is None else records

    def allow_update(self, updated_record):
        """Supply the return value of the separate history persistence layer."""
        self.update.side_effect = None
        self.update.return_value = updated_record

    def run_console_function(self, function, answers=(), *args):
        """Exercise bounded console responses and capture printed messages."""
        responses = list(answers)
        output = StringIO()
        with (
            patch("builtins.input", side_effect=responses) as mock_input,
            redirect_stdout(output),
        ):
            result = function(*args)

        self.assertEqual(mock_input.call_count, len(responses))
        return result, output.getvalue(), mock_input.call_args_list

    def assert_no_update(self, output):
        self.update.assert_not_called()
        self.assertNotIn(SUCCESS_MESSAGE, output)

    def test_display_empty_records_shows_no_records_message(self):
        result, output, _ = self.run_console_function(console.display_records, (), [])

        self.assertIsNone(result)
        self.assertIn("No onboarding records found.", output)
        self.assert_no_update(output)

    def test_display_records_shows_fields_in_record_order(self):
        before = deepcopy(self.records)

        result, output, _ = self.run_console_function(
            console.display_records, (), self.records
        )

        self.assertIsNone(result)
        lines = output.splitlines()
        expected = [
            "1. Alex Jordan Morgan",
            "   Position: Teacher",
            "   Department: Education",
            "   Program: Test Learning Program",
            "   Location: Test Campus",
            "   Start Date: 2027-01-11",
            "   Shore Email: alex@example.org",
            "   Devices: Windows, iPad",
            "   Status: Pending",
        ]
        first = lines.index(expected[0])
        self.assertEqual(lines[first:first + len(expected)], expected)
        self.assertGreater(lines.index("2. Riley Chen"), first)
        self.assertIn("   Shore Email: riley@example.org", lines)
        self.assertIn("   Status: In Progress", lines)
        self.assertEqual(self.records, before)
        self.assert_no_update(output)

    def test_display_records_handles_legacy_rows_with_missing_optional_fields(self):
        legacy = make_record(
            first_name="  Jamie  ",
            middle_name=" ",
            last_name="  Rivera  ",
            devices="",
            department="",
        )
        sparse = {"first_name": "Casey", "last_name": "Lee"}

        _, output, _ = self.run_console_function(
            console.display_records, (), [legacy, sparse]
        )

        lines = output.splitlines()
        self.assertIn("1. Jamie Rivera", lines)
        self.assertIn("2. Casey Lee", lines)
        self.assertEqual(lines.count("   Department: Not specified"), 2)
        self.assertEqual(lines.count("   Devices: None"), 2)
        self.assert_no_update(output)

    def test_display_records_does_not_print_personal_email_or_internal_id(self):
        _, output, _ = self.run_console_function(
            console.display_records, (), [self.records[0]]
        )

        self.assertNotIn(self.records[0]["personal_email"], output)
        self.assertNotIn(self.records[0]["onboarding_id"], output)
        self.assertIn(self.records[0]["shore_email"], output)

    def test_each_history_view_uses_its_own_read_operation(self):
        cases = (
            (
                console.view_pending_onboardings,
                "get_pending_onboardings",
                "PENDING ONBOARDINGS",
            ),
            (console.view_upcoming_hires, "get_upcoming_hires", "UPCOMING HIRES"),
            (
                console.view_onboarding_history,
                "load_onboarding_history",
                "ONBOARDING HISTORY",
            ),
        )

        for function, operation_name, header in cases:
            with self.subTest(view=function.__name__):
                for operation in self.operations.values():
                    operation.reset_mock()

                loader = self.operations[operation_name]
                loader.side_effect = None
                loader.return_value = [self.records[0]]

                result, output, _ = self.run_console_function(function)

                self.assertIsNone(result)
                loader.assert_called_once_with()
                for name, operation in self.operations.items():
                    if name != operation_name:
                        operation.assert_not_called()
                self.assertIn(header, output.splitlines())
                self.assertIn("1. Alex Jordan Morgan", output)
                self.assertNotIn("Riley Chen", output)

    def test_history_views_handle_empty_results_without_requesting_input(self):
        cases = (
            (console.view_pending_onboardings, "get_pending_onboardings"),
            (console.view_upcoming_hires, "get_upcoming_hires"),
            (console.view_onboarding_history, "load_onboarding_history"),
        )

        for function, name in cases:
            with self.subTest(view=function.__name__):
                loader = self.operations[name]
                loader.reset_mock()
                loader.side_effect = None
                loader.return_value = []

                _, output, prompts = self.run_console_function(function)

                loader.assert_called_once_with()
                self.assertIn("No onboarding records found.", output)
                self.assertEqual(prompts, [])
                self.assert_no_update(output)

    def test_history_selection_returns_one_based_record_number(self):
        for selection, expected in (("1", 1), (" 2 ", 2)):
            with self.subTest(selection=selection):
                result, output, prompts = self.run_console_function(
                    console.select_history_record, [selection], self.records
                )

                self.assertEqual(result, expected)
                self.assertIs(type(result), int)
                self.assertEqual(prompts, [call(RECORD_PROMPT)])
                self.assertNotIn("out of range", output)

    def test_history_selection_rejects_noninteger_and_out_of_range_values(self):
        result, output, prompts = self.run_console_function(
            console.select_history_record,
            ["", "abc", "1.5", "0", "-1", "3", "2"],
            self.records,
        )

        self.assertEqual(result, 2)
        self.assertEqual(output.count("Please enter a valid employee number."), 3)
        self.assertEqual(output.count("Employee number is out of range."), 3)
        self.assertEqual(prompts, [call(RECORD_PROMPT)] * 7)

    def test_history_selection_can_be_cancelled_case_insensitively(self):
        for selection in ("c", "C", " C "):
            with self.subTest(selection=selection):
                result, output, prompts = self.run_console_function(
                    console.select_history_record, [selection], self.records
                )

                self.assertIsNone(result)
                self.assertNotIn("Please enter a valid employee number.", output)
                self.assertEqual(prompts, [call(RECORD_PROMPT)])

    def test_history_selection_with_no_records_rejects_numbers_then_cancels(self):
        result, output, prompts = self.run_console_function(
            console.select_history_record, ["1", "C"], []
        )

        self.assertIsNone(result)
        self.assertIn("Employee number is out of range.", output)
        self.assertEqual(prompts, [call(RECORD_PROMPT)] * 2)

    def test_status_selection_maps_all_four_supported_statuses(self):
        options = {
            "1": "Pending",
            "2": "In Progress",
            "3": "Completed",
            "4": "Cancelled",
        }
        for selection, status in options.items():
            with self.subTest(selection=selection):
                result, output, prompts = self.run_console_function(
                    console.select_new_status, [f" {selection} "]
                )

                self.assertEqual(result, status)
                self.assertEqual(prompts, [call(STATUS_PROMPT)])
                for option, label in options.items():
                    self.assertIn(f"{option}. {label}", output.splitlines())
                self.assertIn("5. Cancel", output.splitlines())

    def test_status_selection_retries_invalid_input_then_accepts_valid_status(self):
        result, output, prompts = self.run_console_function(
            console.select_new_status, ["", "9", "Completed", "0", "2"]
        )

        self.assertEqual(result, "In Progress")
        self.assertEqual(output.count("Please choose an option from 1 through 5."), 4)
        self.assertEqual(prompts, [call(STATUS_PROMPT)] * 5)

    def test_status_selection_cancellation_returns_none_not_cancelled_status(self):
        result, output, prompts = self.run_console_function(
            console.select_new_status, [" 5 "]
        )

        self.assertIsNone(result)
        self.assertNotIn("Please choose an option", output)
        self.assertEqual(prompts, [call(STATUS_PROMPT)])

    def test_status_update_with_empty_history_does_not_prompt_or_write(self):
        self.allow_history([])

        result, output, prompts = self.run_console_function(console.update_status)

        self.assertIsNone(result)
        self.history.assert_called_once_with()
        self.assertIn("UPDATE ONBOARDING STATUS", output)
        self.assertIn("No onboarding records found.", output)
        self.assertEqual(prompts, [])
        self.assert_no_update(output)

    def test_status_update_cancellation_at_employee_selection_does_not_write(self):
        self.allow_history()
        before = deepcopy(self.records)

        _, output, prompts = self.run_console_function(console.update_status, ["C"])

        self.history.assert_called_once_with()
        self.assertIn(CANCEL_MESSAGE, output)
        self.assertEqual(prompts, [call(RECORD_PROMPT)])
        self.assertEqual(self.records, before)
        self.assert_no_update(output)

    def test_status_update_cancellation_at_status_selection_does_not_write(self):
        self.allow_history()
        before = deepcopy(self.records)

        _, output, prompts = self.run_console_function(
            console.update_status, ["2", "5"]
        )

        self.assertIn("Employee: Riley Chen", output.splitlines())
        self.assertIn("Current Status: In Progress", output.splitlines())
        self.assertIn(CANCEL_MESSAGE, output)
        self.assertEqual(prompts, [call(RECORD_PROMPT), call(STATUS_PROMPT)])
        self.assertEqual(self.records, before)
        self.assert_no_update(output)

    def test_status_update_requires_explicit_yes_confirmation(self):
        self.allow_history()
        before = deepcopy(self.records)
        for answer in ("", "N", "no", "maybe", "Y please"):
            with self.subTest(answer=answer):
                _, output, prompts = self.run_console_function(
                    console.update_status, ["2", "3", answer]
                )

                self.assertEqual(
                    prompts,
                    [
                        call(RECORD_PROMPT),
                        call(STATUS_PROMPT),
                        call("Change status to 'Completed'? (Y/N): "),
                    ],
                )
                self.assertIn(CANCEL_MESSAGE, output)
                self.assertEqual(self.records, before)
                self.assert_no_update(output)

    def test_confirmed_status_update_delegates_once_for_selected_record(self):
        self.allow_history()
        before = deepcopy(self.records)
        updated = {
            **self.records[1],
            "status": "Completed",
            "updated_at": "2026-12-18T16:30:00+00:00",
        }
        self.allow_update(updated)

        result, output, prompts = self.run_console_function(
            console.update_status, ["2", "3", " YES ", "Test Admin", "Work verified"]
        )

        self.assertIsNone(result)
        self.history.assert_called_once_with()
        self.update.assert_called_once_with(
            self.records[1], "Completed", administrator_name="Test Admin",
            change_reason="Work verified",
        )
        self.assertIn(SUCCESS_MESSAGE, output)
        self.assertIn("Employee: Riley Chen", output.splitlines())
        self.assertIn("Current Status: In Progress", output.splitlines())
        self.assertIn("Status: Completed", output.splitlines())
        self.assertIn(f"Updated: {updated['updated_at']}", output.splitlines())
        self.assertNotIn(CANCEL_MESSAGE, output)
        self.assertEqual(
            prompts,
            [
                call(RECORD_PROMPT),
                call(STATUS_PROMPT),
                call("Change status to 'Completed'? (Y/N): "),
                call("Administrator name: "),
                call("Status change reason: "),
            ],
        )
        self.assertEqual(self.records, before)

    def test_cancelled_status_can_be_selected_and_confirmed(self):
        self.allow_history()
        updated = {**self.records[0], "status": "Cancelled"}
        self.allow_update(updated)

        _, output, _ = self.run_console_function(
            console.update_status, ["1", "4", "y", "Test Admin", "Cancelled by HR"]
        )

        self.update.assert_called_once_with(
            self.records[0], "Cancelled", administrator_name="Test Admin",
            change_reason="Cancelled by HR",
        )
        self.assertIn("Status: Cancelled", output.splitlines())
        self.assertIn(SUCCESS_MESSAGE, output)
        self.assertNotIn(CANCEL_MESSAGE, output)

    def test_status_update_recovers_from_invalid_selections_before_confirmation(self):
        self.allow_history()
        updated = {**self.records[0], "status": "In Progress"}
        self.allow_update(updated)

        _, output, _ = self.run_console_function(
            console.update_status, ["0", "abc", "1", "9", "2", "Y", "Test Admin", "Work started"]
        )

        self.assertIn("Employee number is out of range.", output)
        self.assertIn("Please enter a valid employee number.", output)
        self.assertIn("Please choose an option from 1 through 5.", output)
        self.update.assert_called_once_with(
            self.records[0], "In Progress", administrator_name="Test Admin",
            change_reason="Work started",
        )
        self.assertIn(SUCCESS_MESSAGE, output)

    def test_status_update_reports_backend_failure_without_success_message(self):
        self.allow_history()
        before = deepcopy(self.records)
        error = OSError("Fictional history persistence failure")
        self.update.side_effect = error
        output = StringIO()

        with (
            patch("builtins.input", side_effect=["2", "3", "yes", "Test Admin", "Work verified"]),
            redirect_stdout(output),
        ):
            console.update_status()

        self.assertIn("Status update rejected (OSError).", output.getvalue())
        self.update.assert_called_once_with(
            self.records[1], "Completed", administrator_name="Test Admin",
            change_reason="Work verified",
        )
        self.assertNotIn(SUCCESS_MESSAGE, output.getvalue())
        self.assertEqual(self.records, before)

    def test_employee_from_history_reconstructs_full_record(self):
        record = make_record(
            devices=" Windows, none, , iPad, NONE ",
            additional_programs='[" Outreach ", "", 42, null, "Music"]',
        )
        before = deepcopy(record)

        employee = console.employee_from_history(record)

        self.assertEqual(
            employee,
            Employee(
                first_name="Alex",
                middle_name="Jordan",
                last_name="Morgan",
                job_title="Teacher",
                department="Education",
                program="Test Learning Program",
                additional_programs=["Outreach", "Music"],
                location="Test Campus",
                supervisor="Test Supervisor",
                start_date=date(2027, 1, 11),
                personal_email="alex.personal@example.org",
                device_needs=["Windows", "iPad"],
            ),
        )
        self.assertEqual(record, before)

    def test_employee_from_history_handles_missing_optional_fields(self):
        record = make_record()
        for field in ("middle_name", "department", "devices", "additional_programs"):
            del record[field]

        employee = console.employee_from_history(record)

        self.assertEqual(employee.middle_name, "")
        self.assertEqual(employee.department, "")
        self.assertEqual(employee.device_needs, [])
        self.assertEqual(employee.additional_programs, [])

    def test_employee_from_history_handles_malformed_additional_programs(self):
        for value in ("{bad JSON", "{", 12):
            with self.subTest(value=value):
                employee = console.employee_from_history(
                    make_record(additional_programs=value)
                )
                self.assertEqual(employee.additional_programs, [])

    def test_employee_from_history_ignores_json_that_is_not_a_program_list(self):
        for value in ('{"program": "Outreach"}', '"Outreach"', "null", "42"):
            with self.subTest(value=value):
                employee = console.employee_from_history(
                    make_record(additional_programs=value)
                )
                self.assertEqual(employee.additional_programs, [])

    def test_employee_from_history_rejects_an_invalid_stored_calendar_date(self):
        with self.assertRaises(ValueError):
            console.employee_from_history(make_record(start_date="2027-02-30"))
