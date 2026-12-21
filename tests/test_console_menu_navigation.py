"""Verify main-menu routing without accessing real employee data or Google APIs."""

from contextlib import ExitStack, redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import Mock, call, patch

from src import console


MENU_ACTIONS = (
    ("1", "Create New Onboarding", "create_new_onboarding"),
    ("2", "View Pending Onboardings", "view_pending_onboardings"),
    ("3", "View Upcoming Hires", "view_upcoming_hires"),
    ("4", "View Onboarding History", "view_onboarding_history"),
    ("5", "Update Onboarding Status", "update_status"),
    ("6", "View Audit Log", "view_audit_log"),
    ("7", "View Audit Summary", "view_audit_summary"),
    ("8", "Export Audit Events to CSV", "export_audit_events_report"),
    ("9", "Export Audit Summary to CSV", "export_audit_summary_report"),
    ("10", "Manage Onboarding Checklist", "manage_onboarding_checklist"),
    ("11", "View Onboarding Progress Dashboard", "view_onboarding_progress_dashboard"),
    ("12", "View Overdue Onboarding Alerts", "view_overdue_onboarding_alerts"),
    (
        "13",
        "Review Google Workspace Group Recommendations",
        "review_group_recommendations",
    ),
    (
        "14",
        "View Group Approval Reporting Dashboard",
        "view_group_approval_reporting_dashboard",
    ),
    (
        "15",
        "Export Group Approval Report to CSV",
        "export_group_approval_reporting_csv",
    ),
    ("16", "Reporting Dashboard", "run_reporting_dashboard"),
)

MENU_PROMPT = "Select an option: "
RETURN_PROMPT = "Press Enter to return to the main menu..."
EXIT_MESSAGE = "Exiting Shore IT Onboarding."
INVALID_MESSAGE = "Invalid selection. Please choose 1 through 17."


def menu_cycle():
    """Expected display and prompt sequence for one main menu iteration."""
    return [
        call.display_header(),
        call.display_menu(),
        call.read_input(MENU_PROMPT),
    ]


def action_cycle(action, *, pause=True):
    """Expected sequence of calls when a valid menu action is selected."""
    calls = menu_cycle() + [getattr(call, action)()]
    if pause:
        calls.append(call.read_input(RETURN_PROMPT))
    return calls


class TestConsoleMenuNavigation(TestCase):
    """Exercise the real menu loop while isolating every dispatched workflow."""

    def run_script(self, responses):
        """Capture ordered calls and output for a finite interactive session.

        Every workflow is replaced for the duration of the test, including
        read-only dashboards. An unexpected extra prompt exhausts the input
        sequence and fails the test rather than waiting for terminal input.
        """
        timeline = Mock()

        with ExitStack() as stack:
            for _, _, action in MENU_ACTIONS:
                handler = stack.enter_context(patch.object(console, action))
                timeline.attach_mock(handler, action)

            for name in ("display_header", "display_menu"):
                renderer = stack.enter_context(
                    patch.object(console, name, wraps=getattr(console, name))
                )
                timeline.attach_mock(renderer, name)

            reader = stack.enter_context(
                patch("builtins.input", side_effect=responses)
            )
            timeline.attach_mock(reader, "read_input")

            output = stack.enter_context(redirect_stdout(StringIO()))
            result = console.run_console()

            self.assertIsNone(result)
            self.assertEqual(reader.call_count, len(responses))

        return timeline.mock_calls, output.getvalue()

    def test_every_menu_action_dispatches_only_its_expected_handler(self):
        """All sixteen actions route to their intended handler exactly once."""
        for selection, _, action in MENU_ACTIONS:
            with self.subTest(selection=selection, action=action):
                pause = selection != "16"
                responses = [selection, "", "17"] if pause else [selection, "17"]

                calls, output = self.run_script(responses)

                expected = action_cycle(action, pause=pause) + menu_cycle()
                self.assertEqual(calls, expected)
                self.assertEqual(output.count(EXIT_MESSAGE), 1)
                self.assertNotIn(INVALID_MESSAGE, output)

    def test_exit_immediately_without_dispatching_or_pausing(self):
        """Exit does not execute a workflow or request another input."""
        calls, output = self.run_script(["17"])

        self.assertEqual(calls, menu_cycle())
        self.assertEqual(output.count(EXIT_MESSAGE), 1)
        self.assertNotIn(INVALID_MESSAGE, output)

    def test_invalid_selections_repeat_the_menu_without_running_actions(self):
        invalid = ["", "   ", "0", "18", "-1", "abc", "1,2", "1.0"]

        calls, output = self.run_script([*invalid, "17"])

        self.assertEqual(calls, menu_cycle() * (len(invalid) + 1))
        self.assertEqual(output.count(INVALID_MESSAGE), len(invalid))
        self.assertEqual(output.count(EXIT_MESSAGE), 1)

    def test_invalid_selection_can_be_followed_by_a_valid_action(self):
        calls, output = self.run_script(["invalid", "5", "", "17"])

        expected = (
            menu_cycle()
            + action_cycle("update_status")
            + menu_cycle()
        )
        self.assertEqual(calls, expected)
        self.assertEqual(output.count(INVALID_MESSAGE), 1)
        self.assertEqual(output.count(EXIT_MESSAGE), 1)

    def test_whitespace_is_trimmed_from_menu_selections(self):
        calls, output = self.run_script([" \t2  ", "", " 17\t"])

        expected = action_cycle("view_pending_onboardings") + menu_cycle()
        self.assertEqual(calls, expected)
        self.assertNotIn(INVALID_MESSAGE, output)
        self.assertEqual(output.count(EXIT_MESSAGE), 1)

    def test_multiple_actions_return_to_menu_in_selection_order(self):
        """Verify the reporting submenu returns directly without a pause."""
        calls, output = self.run_script(
            ["1", "", "16", "5", "", "16", "17"]
        )

        expected = (
            action_cycle("create_new_onboarding")
            + action_cycle("run_reporting_dashboard", pause=False)
            + action_cycle("update_status")
            + action_cycle("run_reporting_dashboard", pause=False)
            + menu_cycle()
        )
        self.assertEqual(calls, expected)
        self.assertEqual(output.count(EXIT_MESSAGE), 1)
        self.assertNotIn(INVALID_MESSAGE, output)

    def test_pause_response_is_not_interpreted_as_a_menu_selection(self):
        """Menu-like text entered at the return prompt must not dispatch."""
        calls, output = self.run_script(["10", "1", "17"])

        expected = action_cycle("manage_onboarding_checklist") + menu_cycle()
        self.assertEqual(calls, expected)
        self.assertEqual(output.count(EXIT_MESSAGE), 1)
        self.assertNotIn(INVALID_MESSAGE, output)

    def test_displayed_menu_matches_all_supported_actions_in_order(self):
        output = StringIO()

        with redirect_stdout(output):
            console.display_menu()

        expected = [
            f"{selection}. {label}"
            for selection, label, _ in MENU_ACTIONS
        ] + ["17. Exit"]
        displayed = [
            line.strip() for line in output.getvalue().splitlines()
            if line.strip()
        ]

        self.assertEqual(displayed, expected)
