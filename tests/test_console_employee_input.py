"""Direct tests of employee information collection in the onboarding console."""

from contextlib import redirect_stdout
from datetime import date
from io import StringIO
from unittest import TestCase
from unittest.mock import call, patch

from src import console
from src.employee import Employee


DATE_PROMPT = "Start date (YYYY-MM-DD): "
DEVICE_PROMPT = "Selection: "
REQUIRED_ERROR = "This field is required. Please try again."
DATE_ERROR = "Invalid date. Please use YYYY-MM-DD."
DEVICE_REQUIRED_ERROR = "Please make a selection."
DEVICE_INVALID_ERROR = "Invalid selection. Please choose options 1 through 7."
DEVICE_NONE_ERROR = "'None' cannot be selected with another device."


class TestConsoleEmployeeInput(TestCase):
    """Simulate console input with fictional data and no external side effects."""

    def setUp(self):
        # Input collection alone must never query a live directory, retrieve
        # onboarding history, or persist anything to disk.
        self.prohibited_operations = {}
        for name in (
            "get_workspace_usernames",
            "get_workspace_group_usernames",
            "get_existing_usernames",
            "load_onboarding_history",
            "save_onboarding_record",
            "record_audit_event",
            "create_checklist",
        ):
            patcher = patch.object(
                console,
                name,
                side_effect=AssertionError(
                    f"Unexpected external or persistence operation: {name}"
                ),
            )
            mock_operation = patcher.start()
            self.prohibited_operations[name] = mock_operation
            self.addCleanup(patcher.stop)

    def tearDown(self):
        for mock_operation in self.prohibited_operations.values():
            mock_operation.assert_not_called()

    def run_prompt(self, function, answers, *args):
        """Run a real prompt function with bounded input and captured output."""
        output = StringIO()
        responses = list(answers)
        with (
            patch("builtins.input", side_effect=responses) as mock_input,
            redirect_stdout(output),
        ):
            result = function(*args)

        # Detect prompts accepting an invalid value too early as well as
        # unexpected extra prompts (which raise StopIteration).
        self.assertEqual(mock_input.call_count, len(responses))
        return result, output.getvalue(), mock_input.call_args_list

    def test_required_input_reprompts_until_nonblank(self):
        result, output, prompts = self.run_prompt(
            console.get_required_input,
            ["", " \t ", "  Alex  "],
            "First name: ",
        )

        self.assertEqual(result, "Alex")
        self.assertEqual(output.count(REQUIRED_ERROR), 2)
        self.assertEqual(prompts, [call("First name: ")] * 3)

    def test_start_date_accepts_valid_date_with_surrounding_whitespace(self):
        result, output, prompts = self.run_prompt(
            console.get_start_date, [" 2027-01-11 "]
        )

        self.assertIs(type(result), date)
        self.assertEqual(result, date(2027, 1, 11))
        self.assertNotIn(DATE_ERROR, output)
        self.assertEqual(prompts, [call(DATE_PROMPT)])

    def test_start_date_accepts_valid_leap_day(self):
        result, output, _ = self.run_prompt(
            console.get_start_date, ["2028-02-29"]
        )

        self.assertEqual(result, date(2028, 2, 29))
        self.assertNotIn(DATE_ERROR, output)

    def test_start_date_rejects_empty_and_invalid_calendar_dates(self):
        invalid_dates = [
            "",
            "  ",
            "not a date",
            "01/11/2027",
            "2027-13-01",
            "2027-04-31",
            "2027-02-29",
        ]
        result, output, prompts = self.run_prompt(
            console.get_start_date, [*invalid_dates, "2027-03-01"]
        )

        self.assertEqual(result, date(2027, 3, 1))
        self.assertEqual(output.count(DATE_ERROR), len(invalid_dates))
        self.assertEqual(prompts, [call(DATE_PROMPT)] * (len(invalid_dates) + 1))

    def test_device_menu_contains_all_supported_options(self):
        result, output, prompts = self.run_prompt(
            console.get_device_needs, ["7"]
        )

        self.assertEqual(result, [])
        expected_options = (
            "1. Chromebook",
            "2. Windows Laptop",
            "3. MacBook",
            "4. iPhone",
            "5. iPad",
            "6. Android",
            "7. None",
        )
        self.assertIn("Device Needs", output)
        for option in expected_options:
            with self.subTest(option=option):
                self.assertIn(option, output.splitlines())
        self.assertIn("Enter multiple selections separated by commas.", output)
        self.assertEqual(prompts, [call(DEVICE_PROMPT)])

    def test_each_device_option_returns_expected_internal_name(self):
        expected_devices = {
            "1": "Chromebook",
            "2": "Windows",
            "3": "MacBook",
            "4": "iPhone",
            "5": "iPad",
            "6": "Android",
        }

        for selection, expected in expected_devices.items():
            with self.subTest(selection=selection):
                result, output, prompts = self.run_prompt(
                    console.get_device_needs, [selection]
                )
                self.assertEqual(result, [expected])
                self.assertNotIn(DEVICE_INVALID_ERROR, output)
                self.assertEqual(prompts, [call(DEVICE_PROMPT)])

    def test_device_selection_accepts_multiple_devices_in_selected_order(self):
        result, output, _ = self.run_prompt(
            console.get_device_needs, ["6, 3, 1, 5, 2, 4"]
        )

        self.assertEqual(
            result, ["Android", "MacBook", "Chromebook", "iPad", "Windows", "iPhone"]
        )
        self.assertNotIn(DEVICE_INVALID_ERROR, output)

    def test_device_selection_trims_tokens_and_ignores_empty_separators(self):
        result, output, _ = self.run_prompt(
            console.get_device_needs, ["  3, , 1,, 5,  "]
        )

        self.assertEqual(result, ["MacBook", "Chromebook", "iPad"])
        self.assertNotIn(DEVICE_INVALID_ERROR, output)

    def test_duplicate_devices_are_removed_without_reordering(self):
        result, output, prompts = self.run_prompt(
            console.get_device_needs, [" 2,6,2,3,6,3 "]
        )

        self.assertEqual(result, ["Windows", "Android", "MacBook"])
        self.assertEqual(prompts, [call(DEVICE_PROMPT)])
        self.assertNotIn(DEVICE_INVALID_ERROR, output)

    def test_none_selected_alone_returns_empty_device_list(self):
        result, output, prompts = self.run_prompt(
            console.get_device_needs, [" 7 "]
        )

        self.assertEqual(result, [])
        self.assertIsInstance(result, list)
        self.assertNotIn(DEVICE_NONE_ERROR, output)
        self.assertEqual(prompts, [call(DEVICE_PROMPT)])

    def test_blank_device_selection_reprompts(self):
        result, output, prompts = self.run_prompt(
            console.get_device_needs, ["", " \t ", "1"]
        )

        self.assertEqual(result, ["Chromebook"])
        self.assertEqual(output.count(DEVICE_REQUIRED_ERROR), 2)
        self.assertEqual(prompts, [call(DEVICE_PROMPT)] * 3)

    def test_invalid_device_selection_is_rejected_without_partial_result(self):
        invalid_selections = ["0", "8", "Windows", "2,9", "x,1"]
        result, output, prompts = self.run_prompt(
            console.get_device_needs, [*invalid_selections, "5"]
        )

        self.assertEqual(result, ["iPad"])
        self.assertEqual(output.count(DEVICE_INVALID_ERROR), len(invalid_selections))
        self.assertEqual(
            prompts, [call(DEVICE_PROMPT)] * (len(invalid_selections) + 1)
        )

    def test_none_cannot_be_combined_with_an_actual_device(self):
        result, output, prompts = self.run_prompt(
            console.get_device_needs,
            ["7,1", "2,7", "1,7,3", "7"],
        )

        self.assertEqual(result, [])
        self.assertEqual(output.count(DEVICE_NONE_ERROR), 3)
        self.assertEqual(prompts, [call(DEVICE_PROMPT)] * 4)

    def test_device_selection_recovers_from_multiple_validation_errors(self):
        result, output, prompts = self.run_prompt(
            console.get_device_needs,
            [" ", "1,8", "7,3", "4,4,6"],
        )

        self.assertEqual(result, ["iPhone", "Android"])
        self.assertEqual(output.count(DEVICE_REQUIRED_ERROR), 1)
        self.assertEqual(output.count(DEVICE_INVALID_ERROR), 1)
        self.assertEqual(output.count(DEVICE_NONE_ERROR), 1)
        self.assertEqual(prompts, [call(DEVICE_PROMPT)] * 4)

    def test_collect_complete_employee_with_multiple_programs_and_devices(self):
        result, output, prompts = self.run_prompt(
            console.collect_employee_information,
            [
                "  Alex  ",
                "  Jordan  ",
                "  Morgan  ",
                "  Teacher  ",
                "  Education  ",
                "  Primary Program  ",
                "  Secondary Program, , Outreach,  Primary Program,  ",
                "  Test Campus  ",
                "  Taylor Example  ",
                "  alex.personal@example.org  ",
                "  2027-01-11  ",
                "  2,6,2  ",
            ],
        )

        expected = Employee(
            first_name="Alex",
            middle_name="Jordan",
            last_name="Morgan",
            job_title="Teacher",
            department="Education",
            program="Primary Program",
            additional_programs=[
                "Secondary Program",
                "Outreach",
                "Primary Program",
            ],
            location="Test Campus",
            supervisor="Taylor Example",
            personal_email="alex.personal@example.org",
            start_date=date(2027, 1, 11),
            device_needs=["Windows", "Android"],
        )
        self.assertIsInstance(result, Employee)
        self.assertEqual(result, expected)
        self.assertEqual(result.full_name, "Alex Jordan Morgan")
        self.assertEqual(
            result.all_programs, ["Primary Program", "Secondary Program", "Outreach"]
        )

        self.assertIn("CREATE NEW ONBOARDING", output)
        self.assertNotIn(REQUIRED_ERROR, output)
        self.assertEqual(
            prompts,
            [
                call("First name: "),
                call("Middle name (optional): "),
                call("Last name: "),
                call("Position: "),
                call("Department: "),
                call("Primary program (enter None if not applicable): "),
                call("Additional programs (comma-separated, optional): "),
                call("Location: "),
                call("Supervisor: "),
                call("Personal email: "),
                call(DATE_PROMPT),
                call(DEVICE_PROMPT),
            ],
        )

    def test_collect_employee_supports_blank_optional_fields_and_no_devices(self):
        result, output, _ = self.run_prompt(
            console.collect_employee_information,
            [
                "Jamie",
                "  ",
                "Rivera",
                "Support Specialist",
                "Administration",
                "None",
                "",
                "Test Campus",
                "Parker Example",
                "jamie@example.org",
                "2027-01-11",
                "7",
            ],
        )

        self.assertEqual(
            result,
            Employee(
                first_name="Jamie",
                last_name="Rivera",
                job_title="Support Specialist",
                department="Administration",
                program="None",
                location="Test Campus",
                supervisor="Parker Example",
                start_date=date(2027, 1, 11),
                personal_email="jamie@example.org",
            ),
        )
        self.assertEqual(result.middle_name, "")
        self.assertEqual(result.additional_programs, [])
        self.assertEqual(result.device_needs, [])
        self.assertEqual(result.full_name, "Jamie Rivera")
        self.assertNotIn(REQUIRED_ERROR, output)

    def test_collect_employee_retries_invalid_required_fields_date_and_devices(self):
        result, output, _ = self.run_prompt(
            console.collect_employee_information,
            [
                "", "  Riley  ",       # First name
                "",                   # Optional middle name
                " ", " Chen ",        # Last name
                "", " Teacher ",      # Position
                "", " Education ",    # Department
                "", " Test Program ", # Primary program
                ", , ",               # No additional programs
                "", " Test Campus ",  # Location
                "", " Test Lead ",    # Supervisor
                "", " riley@example.org ",  # Personal email
                "2027-02-30", "2027-02-28",
                "", "9", "7,1", "1,1,5",
            ],
        )

        self.assertEqual(result.first_name, "Riley")
        self.assertEqual(result.last_name, "Chen")
        self.assertEqual(result.job_title, "Teacher")
        self.assertEqual(result.department, "Education")
        self.assertEqual(result.program, "Test Program")
        self.assertEqual(result.location, "Test Campus")
        self.assertEqual(result.supervisor, "Test Lead")
        self.assertEqual(result.personal_email, "riley@example.org")
        self.assertEqual(result.start_date, date(2027, 2, 28))
        self.assertEqual(result.additional_programs, [])
        self.assertEqual(result.device_needs, ["Chromebook", "iPad"])

        self.assertEqual(output.count(REQUIRED_ERROR), 8)
        self.assertEqual(output.count(DATE_ERROR), 1)
        self.assertEqual(output.count(DEVICE_REQUIRED_ERROR), 1)
        self.assertEqual(output.count(DEVICE_INVALID_ERROR), 1)
        self.assertEqual(output.count(DEVICE_NONE_ERROR), 1)

    def test_collect_employee_preserves_unicode_names_and_programs(self):
        result, _, _ = self.run_prompt(
            console.collect_employee_information,
            [
                " José ",
                " Ángel ",
                " Muñoz ",
                " Teacher ",
                " Education ",
                " Educación ",
                " Música, Arte ",
                " Test Campus ",
                " Test Lead ",
                " jose@example.org ",
                "2027-01-11",
                "7",
            ],
        )

        self.assertEqual(result.full_name, "José Ángel Muñoz")
        self.assertEqual(result.program, "Educación")
        self.assertEqual(result.additional_programs, ["Música", "Arte"])

    def test_input_interruption_propagates_without_constructing_employee(self):
        # An interruption during collection must not create a partial Employee.
        for exception in (EOFError(), KeyboardInterrupt()):
            with self.subTest(exception=type(exception).__name__):
                with (
                    patch("builtins.input", side_effect=["Alex", "", exception]),
                    patch.object(console, "Employee") as constructor,
                    redirect_stdout(StringIO()),
                    self.assertRaises(type(exception)),
                ):
                    console.collect_employee_information()

                constructor.assert_not_called()
