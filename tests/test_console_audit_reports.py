"""Direct tests of read-only console audit summaries and CSV export workflows."""

from contextlib import redirect_stdout
from copy import deepcopy
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import call, patch

from src import console


FILTER_PROMPTS = [
    call("Employee email contains (optional): "),
    call("Event type (optional): "),
    call("Start date (YYYY-MM-DD, optional): "),
    call("End date (YYYY-MM-DD, optional): "),
]
FIXED_TIME = datetime(2026, 12, 18, 20, 0, 0, 123456, tzinfo=UTC)
EVENTS_PATH = Path("reports") / "audit_events_20261218_200000_123456.csv"
SUMMARY_PATH = Path("reports") / "audit_summary_20261218_200000_123456.csv"
NO_EVENTS_MESSAGE = "No audit events found. No CSV was created."
NO_MATCH_MESSAGE = "No matching audit events found. No CSV was created."


def make_event(event_type, employee_email, **details):
    """Construct a fictional audit record without touching the real log."""
    return {
        "timestamp": "2026-12-18T19:00:00+00:00",
        "event_type": event_type,
        "employee_email": employee_email,
        "details": details,
    }


def make_events():
    return [
        make_event(
            "verification_completed", "alex@example.org",
            verification_complete=True,
        ),
        make_event(
            "verification_completed", "riley@example.org",
            verification_complete=False,
        ),
        make_event("verification_completed", "casey@example.org"),
        make_event("override_approved", "riley@example.org"),
        make_event("override_declined", "casey@example.org"),
        make_event("onboarding_created", "alex@example.org"),
        make_event("onboarding_cancelled", "casey@example.org"),
    ]


def make_summary():
    """Independent example of the summary contract consumed by the console."""
    return {
        "total_events": 7,
        "unique_employee_emails": 3,
        "events_by_type": {
            "verification_completed": 3,
            "override_approved": 1,
            "override_declined": 1,
            "onboarding_created": 1,
            "onboarding_cancelled": 1,
        },
        "verification_outcomes": {
            "successful": 1,
            "incomplete": 1,
            "unknown": 1,
        },
        "overrides_approved": 1,
        "overrides_declined": 1,
        "onboardings_created": 1,
        "onboardings_cancelled": 1,
    }


class TestConsoleAuditReports(TestCase):
    """Verify console orchestration and output, isolating every backend."""

    def setUp(self):
        self.operations = {}
        for name in (
            "load_audit_events",
            "filter_audit_events",
            "summarize_audit_events",
            "export_audit_events_csv",
            "export_audit_summary_csv",
        ):
            patcher = patch.object(
                console,
                name,
                side_effect=AssertionError(f"Unexpected reporting operation: {name}"),
            )
            self.operations[name] = patcher.start()
            self.addCleanup(patcher.stop)

        self.load_events = self.operations["load_audit_events"]
        self.filter_events = self.operations["filter_audit_events"]
        self.summarize = self.operations["summarize_audit_events"]
        self.export_events = self.operations["export_audit_events_csv"]
        self.export_summary = self.operations["export_audit_summary_csv"]
        self.events = make_events()
        self.summary = make_summary()

        self.prohibited_operations = {}
        for name in (
            "record_audit_event",
            "save_onboarding_record",
            "update_onboarding_status",
            "get_workspace_usernames",
            "get_workspace_group_usernames",
            "create_checklist",
        ):
            patcher = patch.object(
                console,
                name,
                side_effect=AssertionError(
                    f"Unexpected write or API operation: {name}"
                ),
            )
            self.prohibited_operations[name] = patcher.start()
            self.addCleanup(patcher.stop)

        clock_patch = patch.object(console, "datetime", wraps=datetime)
        self.clock = clock_patch.start()
        self.clock.now.return_value = FIXED_TIME
        self.addCleanup(clock_patch.stop)

    def tearDown(self):
        for operation in self.prohibited_operations.values():
            operation.assert_not_called()

    @staticmethod
    def allow(operation, value):
        operation.side_effect = None
        operation.return_value = value

    def allow_read(self, events=None):
        self.allow(self.load_events, self.events if events is None else events)

    def run_report(self, function, answers=()):
        """Execute the real console function with finite input and output capture."""
        responses = list(answers)
        output = StringIO()
        with (
            patch("builtins.input", side_effect=responses) as mock_input,
            redirect_stdout(output),
        ):
            result = function()

        self.assertIsNone(result)
        self.assertEqual(mock_input.call_count, len(responses))
        return output.getvalue(), mock_input.call_args_list

    def assert_no_export(self, output):
        self.export_events.assert_not_called()
        self.export_summary.assert_not_called()
        self.clock.now.assert_not_called()
        self.assertNotIn("Exported ", output)

    def assert_filter_called(self, email="", event_type="", start="", end=""):
        self.filter_events.assert_called_once_with(
            self.events,
            employee_email=email,
            event_type=event_type,
            start_date=start,
            end_date=end,
        )

    def test_view_audit_summary_renders_all_aggregate_sections(self):
        self.allow_read()
        self.allow(self.summarize, self.summary)
        events_before = deepcopy(self.events)
        summary_before = deepcopy(self.summary)

        output, prompts = self.run_report(console.view_audit_summary)

        self.load_events.assert_called_once_with()
        self.summarize.assert_called_once_with(self.events)
        self.filter_events.assert_not_called()
        self.assertEqual(prompts, [])
        expected_lines = [
            "AUDIT SUMMARY REPORT",
            "Total audit events: 7",
            "Unique employee emails: 3",
            "EVENT COUNTS BY TYPE",
            "verification_completed: 3",
            "override_approved: 1",
            "override_declined: 1",
            "onboarding_created: 1",
            "onboarding_cancelled: 1",
            "GOOGLE WORKSPACE VERIFICATION OUTCOMES",
            "Successful: 1",
            "Incomplete: 1",
            "Unknown: 1",
            "ADMINISTRATOR OVERRIDES",
            "Approved: 1",
            "Declined: 1",
            "ONBOARDING OUTCOMES",
            "Created: 1",
            "Cancelled: 1",
        ]
        lines = output.splitlines()
        for line in expected_lines:
            with self.subTest(line=line):
                self.assertIn(line, lines)
        positions = [lines.index(line) for line in expected_lines]
        self.assertEqual(positions, sorted(positions))
        for event in self.events:
            self.assertNotIn(event["employee_email"], output)
        self.assertEqual(self.events, events_before)
        self.assertEqual(self.summary, summary_before)
        self.assert_no_export(output)

    def test_view_audit_summary_displays_zero_outcome_counts(self):
        events = [make_event("status_updated", "alex@example.org")]
        summary = {
            "total_events": 1,
            "unique_employee_emails": 1,
            "events_by_type": {"status_updated": 1},
            "verification_outcomes": {
                "successful": 0,
                "incomplete": 0,
                "unknown": 0,
            },
            "overrides_approved": 0,
            "overrides_declined": 0,
            "onboardings_created": 0,
            "onboardings_cancelled": 0,
        }
        self.allow_read(events)
        self.allow(self.summarize, summary)

        output, prompts = self.run_report(console.view_audit_summary)

        for line in (
            "Total audit events: 1",
            "Unique employee emails: 1",
            "status_updated: 1",
            "Successful: 0",
            "Incomplete: 0",
            "Unknown: 0",
            "Approved: 0",
            "Declined: 0",
            "Created: 0",
            "Cancelled: 0",
        ):
            self.assertIn(line, output.splitlines())
        self.summarize.assert_called_once_with(events)
        self.assertEqual(prompts, [])
        self.assert_no_export(output)

    def test_view_audit_summary_with_empty_log_does_not_summarize(self):
        self.allow_read([])

        output, prompts = self.run_report(console.view_audit_summary)

        self.assertIn("No audit events found.", output)
        self.summarize.assert_not_called()
        self.assertEqual(prompts, [])
        self.assert_no_export(output)

    def test_all_audit_report_workflows_handle_log_read_failures(self):
        functions = (
            console.view_audit_summary,
            console.export_audit_events_report,
            console.export_audit_summary_report,
        )
        for function in functions:
            for exception_type in (OSError, ValueError, TypeError):
                with self.subTest(
                    function=function.__name__, error=exception_type.__name__
                ):
                    self.load_events.reset_mock()
                    self.load_events.side_effect = exception_type(
                        "Fictional sensitive diagnostic"
                    )

                    output, prompts = self.run_report(function)

                    self.load_events.assert_called_once_with()
                    self.assertIn(
                        f"Unable to read audit log ({exception_type.__name__}).",
                        output,
                    )
                    self.assertNotIn("Fictional sensitive diagnostic", output)
                    self.assertEqual(prompts, [])
                    self.filter_events.assert_not_called()
                    self.summarize.assert_not_called()
                    self.assert_no_export(output)

    def test_export_events_with_empty_log_does_not_request_filters(self):
        self.allow_read([])

        output, prompts = self.run_report(console.export_audit_events_report)

        self.assertIn("EXPORT AUDIT EVENTS TO CSV", output)
        self.assertIn(NO_EVENTS_MESSAGE, output)
        self.assertEqual(prompts, [])
        self.filter_events.assert_not_called()
        self.summarize.assert_not_called()
        self.assert_no_export(output)

    def test_export_events_with_blank_filters_passes_all_matching_events(self):
        self.allow_read()
        self.allow(self.filter_events, self.events)
        self.allow(self.export_events, EVENTS_PATH)
        before = deepcopy(self.events)

        output, prompts = self.run_report(
            console.export_audit_events_report, ["", " ", "", "  "]
        )

        self.load_events.assert_called_once_with()
        self.assertEqual(prompts, FILTER_PROMPTS)
        self.assert_filter_called()
        self.export_events.assert_called_once_with(self.events, EVENTS_PATH)
        self.clock.now.assert_called_once_with(UTC)
        self.assertIn(f"Exported 7 audit events to: {EVENTS_PATH}", output)
        self.assertEqual(self.events, before)
        self.export_summary.assert_not_called()
        self.summarize.assert_not_called()

    def test_export_events_passes_trimmed_filters_and_only_matching_records(self):
        self.allow_read()
        matching = [self.events[1]]
        self.allow(self.filter_events, matching)
        self.allow(self.export_events, EVENTS_PATH)
        before = deepcopy(self.events)

        output, prompts = self.run_report(
            console.export_audit_events_report,
            [
                "  riley@example.org  ",
                " verification_completed ",
                " 2026-12-17 ",
                " 2026-12-18 ",
            ],
        )

        self.assertEqual(prompts, FILTER_PROMPTS)
        self.assert_filter_called(
            "riley@example.org",
            "verification_completed",
            "2026-12-17",
            "2026-12-18",
        )
        self.export_events.assert_called_once_with(matching, EVENTS_PATH)
        self.assertIn(f"Exported 1 audit events to: {EVENTS_PATH}", output)
        self.assertEqual(self.events, before)
        self.export_summary.assert_not_called()
        self.summarize.assert_not_called()

    def test_export_events_with_invalid_search_stops_before_export(self):
        self.allow_read()
        self.filter_events.side_effect = ValueError("Invalid start date")

        output, prompts = self.run_report(
            console.export_audit_events_report, ["", "", "not-a-date", ""]
        )

        self.assertEqual(prompts, FILTER_PROMPTS)
        self.assert_filter_called(start="not-a-date")
        self.assertIn("Invalid audit search: Invalid start date", output)
        self.assert_no_export(output)

    def test_export_events_with_no_matches_does_not_create_csv(self):
        self.allow_read()
        self.allow(self.filter_events, [])

        output, prompts = self.run_report(
            console.export_audit_events_report,
            ["absent@example.org", "", "", ""],
        )

        self.assertEqual(prompts, FILTER_PROMPTS)
        self.assert_filter_called(email="absent@example.org")
        self.assertIn(NO_MATCH_MESSAGE, output)
        self.assert_no_export(output)

    def test_export_events_handles_backend_failures_without_success_message(self):
        self.allow_read()
        self.allow(self.filter_events, self.events)

        for exception_type in (OSError, ValueError, TypeError):
            with self.subTest(error=exception_type.__name__):
                self.export_events.reset_mock()
                self.export_events.side_effect = exception_type(
                    "Fictional sensitive diagnostic"
                )

                output, prompts = self.run_report(
                    console.export_audit_events_report, ["", "", "", ""]
                )

                self.assertEqual(prompts, FILTER_PROMPTS)
                self.export_events.assert_called_once_with(self.events, EVENTS_PATH)
                self.assertIn(
                    f"Unable to export audit events ({exception_type.__name__}).",
                    output,
                )
                self.assertNotIn("Fictional sensitive diagnostic", output)
                self.assertNotIn("Exported ", output)
                self.export_summary.assert_not_called()

    def test_export_summary_with_empty_log_does_not_generate_report(self):
        self.allow_read([])

        output, prompts = self.run_report(console.export_audit_summary_report)

        self.assertIn("EXPORT AUDIT SUMMARY TO CSV", output)
        self.assertIn(NO_EVENTS_MESSAGE, output)
        self.assertEqual(prompts, [])
        self.summarize.assert_not_called()
        self.filter_events.assert_not_called()
        self.assert_no_export(output)

    def test_export_summary_sends_aggregate_not_raw_events_to_exporter(self):
        self.allow_read()
        self.allow(self.summarize, self.summary)
        self.allow(self.export_summary, SUMMARY_PATH)
        before_events = deepcopy(self.events)
        before_summary = deepcopy(self.summary)

        output, prompts = self.run_report(console.export_audit_summary_report)

        self.assertEqual(prompts, [])
        self.load_events.assert_called_once_with()
        self.summarize.assert_called_once_with(self.events)
        self.export_summary.assert_called_once_with(self.summary, SUMMARY_PATH)
        self.clock.now.assert_called_once_with(UTC)
        self.assertIn(
            f"Exported summary of 7 audit events to: {SUMMARY_PATH}", output
        )
        self.filter_events.assert_not_called()
        self.export_events.assert_not_called()
        self.assertEqual(self.events, before_events)
        self.assertEqual(self.summary, before_summary)
        for event in self.events:
            self.assertNotIn(event["employee_email"], output)

    def test_export_summary_handles_aggregation_failures_before_creating_csv(self):
        self.allow_read()

        for exception_type in (OSError, ValueError, TypeError):
            with self.subTest(error=exception_type.__name__):
                self.summarize.reset_mock()
                self.summarize.side_effect = exception_type(
                    "Fictional sensitive diagnostic"
                )

                output, prompts = self.run_report(console.export_audit_summary_report)

                self.assertEqual(prompts, [])
                self.summarize.assert_called_once_with(self.events)
                self.assertIn(
                    f"Unable to export audit summary ({exception_type.__name__}).",
                    output,
                )
                self.assertNotIn("Fictional sensitive diagnostic", output)
                self.assert_no_export(output)

    def test_export_summary_handles_exporter_failures_without_success_message(self):
        self.allow_read()
        self.allow(self.summarize, self.summary)

        for exception_type in (OSError, ValueError, TypeError):
            with self.subTest(error=exception_type.__name__):
                self.export_summary.reset_mock()
                self.export_summary.side_effect = exception_type(
                    "Fictional sensitive diagnostic"
                )

                output, prompts = self.run_report(console.export_audit_summary_report)

                self.assertEqual(prompts, [])
                self.export_summary.assert_called_once_with(self.summary, SUMMARY_PATH)
                self.assertIn(
                    f"Unable to export audit summary ({exception_type.__name__}).",
                    output,
                )
                self.assertNotIn("Fictional sensitive diagnostic", output)
                self.assertNotIn("Exported ", output)
                self.export_events.assert_not_called()
                self.filter_events.assert_not_called()
