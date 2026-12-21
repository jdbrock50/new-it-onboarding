"""Regression tests for stale report selections and oversized numeric inputs."""

from contextlib import contextmanager, redirect_stdout
from io import StringIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src import console_reporting_dashboard as dashboard


@contextmanager
def oversized_integer_input():
    """Use a real integer conversion limit and restore the process setting."""
    original_limit = sys.get_int_max_str_digits()
    limit = sys.int_info.str_digits_check_threshold
    sys.set_int_max_str_digits(limit)
    try:
        yield "9" * (limit + 1)
    finally:
        sys.set_int_max_str_digits(original_limit)


class TestReportingDashboardReliability(TestCase):
    """Exercise the real console with fictional files in a temporary directory."""

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.reports = Path(directory.name) / "reports"
        self.reports.mkdir()

        self.newest = self.reports / "audit_events_20270215_100000_000000.csv"
        self.older = self.reports / "audit_summary_20270214_100000_000000.csv"
        self.newest.write_text("fictional,newest\n", encoding="utf-8")
        self.older.write_text("fictional,older\n", encoding="utf-8")

    def snapshot(self):
        """Capture report bytes and modification times outside console calls."""
        return {
            path.name: (path.read_bytes(), path.stat().st_mtime_ns)
            for path in self.reports.iterdir()
            if path.is_file()
        }

    def run_script(self, responses):
        """Supply finite responses, including a simulated external file action."""
        answers = iter(responses)

        def read_input(prompt=""):
            response = next(answers)
            return response() if callable(response) else response

        output = StringIO()
        with (
            patch("builtins.input", side_effect=read_input) as reader,
            redirect_stdout(output),
        ):
            result = dashboard.run_reporting_dashboard(self.reports)

        self.assertIsNone(result)
        self.assertEqual(reader.call_count, len(responses))
        self.assertEqual(output.getvalue().count("Returning to main menu."), 1)
        return output.getvalue()

    def test_oversized_report_number_is_rejected_then_valid_selection_works(self):
        """Digit-only input can still fail integer conversion."""
        before = self.snapshot()

        with (
            oversized_integer_input() as invalid,
            patch.object(
                dashboard, "get_report_details", wraps=dashboard.get_report_details
            ) as lookup,
        ):
            output = self.run_script(["5", invalid, "", "5", "1", "", "7"])

        self.assertEqual(output.count("Invalid report selection."), 1)
        self.assertEqual(output.count(f"Filename: {self.newest.name}"), 1)
        self.assertNotIn("Unable to retrieve reports", output)
        lookup.assert_called_once_with(self.newest.name, self.reports)
        self.assertEqual(self.snapshot(), before)

    def test_oversized_recent_limit_is_rejected_then_valid_limit_works(self):
        """The invalid limit never reaches the reporting service."""
        before = self.snapshot()

        with (
            oversized_integer_input() as invalid,
            patch.object(
                dashboard, "get_recent_reports", wraps=dashboard.get_recent_reports
            ) as recent,
        ):
            output = self.run_script(["6", invalid, "", "6", "1", "", "7"])

        self.assertEqual(output.count("Invalid report limit."), 1)
        self.assertIn("Requested report limit: 1", output)
        self.assertIn(self.newest.name, output)
        self.assertNotIn(self.older.name, output)
        self.assertNotIn("Unable to retrieve reports", output)
        recent.assert_called_once_with(1, self.reports)
        self.assertEqual(self.snapshot(), before)

    def test_removed_report_is_not_replaced_by_another_report_at_same_index(self):
        """A file can disappear between listing and selection."""
        before = self.snapshot()

        def remove_selected_and_choose():
            # Simulate an external change after the dashboard has listed files.
            self.newest.unlink()
            return "1"

        with (
            patch.object(
                dashboard, "get_report_details", wraps=dashboard.get_report_details
            ) as lookup,
            patch.object(
                Path, "open",
                side_effect=AssertionError("Dashboard must not open report contents"),
            ),
        ):
            output = self.run_script(["5", remove_selected_and_choose, "", "7"])

        lookup.assert_called_once_with(self.newest.name, self.reports)
        self.assertIn(self.newest.name, output)
        self.assertIn("The selected report is no longer available.", output)
        self.assertNotIn("Filename:", output)
        self.assertNotIn("Access mode: Read-only metadata", output)
        self.assertFalse(self.newest.exists())
        self.assertEqual(self.snapshot(), {self.older.name: before[self.older.name]})

    def test_report_replaced_by_directory_is_rejected_then_menu_recovers(self):
        """Re-validation excludes a path that is no longer a regular file."""
        before = self.snapshot()

        def replace_selected_and_choose():
            self.newest.unlink()
            self.newest.mkdir()
            return "1"

        with patch.object(
            Path, "open",
            side_effect=AssertionError("Dashboard must not open report contents"),
        ):
            output = self.run_script(
                ["5", replace_selected_and_choose, "", "5", "1", "", "7"]
            )

        self.assertEqual(
            output.count("The selected report is no longer available."), 1
        )
        self.assertNotIn(f"Filename: {self.newest.name}", output)
        self.assertEqual(output.count(f"Filename: {self.older.name}"), 1)
        self.assertTrue(self.newest.is_dir())
        self.assertEqual(list(self.newest.iterdir()), [])
        self.assertEqual(self.snapshot(), {self.older.name: before[self.older.name]})

    def test_service_error_is_redacted_and_menu_allows_retry(self):
        """Do not reveal local paths or other exception message contents."""
        before = self.snapshot()
        real_discover = dashboard.discover_reports

        def retrieve_reports(directory):
            if discover.call_count == 1:
                raise PermissionError("private-path-example / confidential detail")
            return real_discover(directory)

        with patch.object(
            dashboard, "discover_reports", side_effect=retrieve_reports
        ) as discover:
            output = self.run_script(["2", "", "2", "", "7"])

        self.assertIn("Unable to retrieve reports (PermissionError).", output)
        self.assertNotIn("private-path-example", output)
        self.assertNotIn("confidential detail", output)
        self.assertIn(self.newest.name, output)
        self.assertIn(self.older.name, output)
        self.assertEqual(discover.call_count, 2)
        self.assertEqual(self.snapshot(), before)
