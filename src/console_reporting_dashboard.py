
"""Interactive, read-only reporting dashboard console."""

import re
from datetime import date, datetime
from pathlib import Path

from src.report_inventory import (
    DEFAULT_REPORTS_DIRECTORY,
    ReportFile,
    ReportType,
    discover_reports,
)
from src.reporting_dashboard import (
    DEFAULT_RECENT_REPORT_LIMIT,
    filter_reports_by_date_range,
    filter_reports_by_type,
    generate_report_summary,
    get_recent_reports,
    get_report_details,
)

REPORT_TYPE_LABELS = {
    ReportType.AUDIT_EVENTS: "Audit Events",
    ReportType.AUDIT_SUMMARY: "Audit Summary",
    ReportType.GROUP_APPROVAL: "Group Approval",
}


REPORT_TYPE_SELECTIONS = {
    "1": ReportType.AUDIT_EVENTS,
    "2": ReportType.AUDIT_SUMMARY,
    "3": ReportType.GROUP_APPROVAL,
}


def _display_menu() -> None:
    """Display the reporting dashboard menu."""
    print()
    print("=" * 65)
    print("Reporting Dashboard")
    print("=" * 65)
    print("1. View Report Summary")
    print("2. List All Reports")
    print("3. Filter Reports by Type")
    print("4. Filter Reports by Date Range")
    print("5. View Report Details")
    print("6. View Most Recent Reports")
    print("7. Return to Main Menu")
    print("=" * 65)
    print("Read-only reporting mode")


def _format_timestamp(
    timestamp: datetime | None,
) -> str:
    """Format a report generation timestamp."""
    if timestamp is None:
        return "N/A"

    return timestamp.strftime(
        "%Y-%m-%d %H:%M:%S.%f UTC"
    )


def _display_report_list(
    reports: list[ReportFile],
) -> None:
    """Display numbered report metadata."""
    if not reports:
        print("No reports found.")
        return

    print(f"Reports found: {len(reports)}")
    print("-" * 65)

    for index, report in enumerate(
        reports,
        start=1,
    ):
        report_type = REPORT_TYPE_LABELS[
            report.report_type
        ]

        generated = _format_timestamp(
            report.generated_at
        )

        print(f"{index}. {report.filename}")
        print(f"   Type: {report_type}")
        print(f"   Generated: {generated}")
        print(f"   Size: {report.size_bytes:,} bytes")
        print()


def _view_report_summary(
    reports_directory: str | Path,
) -> None:
    """Display the report inventory summary."""
    summary = generate_report_summary(
        reports_directory
    )

    print()
    print("Report Summary")
    print("-" * 65)
    print(f"Total reports: {summary.total_reports}")
    print(
        f"Total size: "
        f"{summary.total_size_bytes:,} bytes"
    )

    print()
    print("Reports by category:")

    for report_type, label in REPORT_TYPE_LABELS.items():
        count = summary.count_by_type[report_type]
        print(f"  {label}: {count}")

    oldest = _format_timestamp(
        summary.oldest_report_at
    )

    newest = _format_timestamp(
        summary.newest_report_at
    )

    print()
    print(f"Oldest report: {oldest}")
    print(f"Newest report: {newest}")


def _list_all_reports(
    reports_directory: str | Path,
) -> None:
    """Display all recognized reports."""
    print()
    print("All Reports")
    print("-" * 65)

    reports = discover_reports(
        reports_directory
    )

    _display_report_list(reports)


def _filter_by_type(
    reports_directory: str | Path,
) -> None:
    """Filter the report inventory by category."""
    print()
    print("Filter Reports by Type")
    print("-" * 65)
    print("1. Audit Events")
    print("2. Audit Summary")
    print("3. Group Approval")

    selection = input(
        "Select a report type: "
    ).strip()

    report_type = REPORT_TYPE_SELECTIONS.get(
        selection
    )

    if report_type is None:
        print("Invalid report type.")
        return

    reports = filter_reports_by_type(
        report_type,
        reports_directory,
    )

    print()
    print(
        f"Report category: "
        f"{REPORT_TYPE_LABELS[report_type]}"
    )

    _display_report_list(reports)


def _parse_date(value: str) -> date:
    """Parse a strict YYYY-MM-DD calendar date."""
    if re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}",
        value,
    ) is None:
        raise ValueError(
            "Date must use YYYY-MM-DD format."
        )

    return date.fromisoformat(value)


def _filter_by_date_range(
    reports_directory: str | Path,
) -> None:
    """Filter reports by an inclusive UTC date range."""
    print()
    print("Filter Reports by Date Range")
    print("-" * 65)
    print("Enter dates in YYYY-MM-DD format.")
    print("Dates are evaluated in UTC.")

    start_value = input(
        "Start date: "
    ).strip()

    try:
        start_date = _parse_date(start_value)
    except ValueError:
        print(
            "Invalid date. "
            "Use YYYY-MM-DD format."
        )
        return

    end_value = input(
        "End date: "
    ).strip()

    try:
        end_date = _parse_date(end_value)
    except ValueError:
        print(
            "Invalid date. "
            "Use YYYY-MM-DD format."
        )
        return

    if start_date > end_date:
        print(
            "Start date must not be later "
            "than end date."
        )
        return

    reports = filter_reports_by_date_range(
        start_date,
        end_date,
        reports_directory,
    )

    print()
    print(
        f"Date range: {start_date} "
        f"through {end_date} (UTC)"
    )

    _display_report_list(reports)


def _view_report_details(
    reports_directory: str | Path,
) -> None:
    """Display metadata for a selected report."""
    print()
    print("Select a Report")
    print("-" * 65)

    reports = discover_reports(
        reports_directory
    )

    if not reports:
        print("No reports found.")
        return

    _display_report_list(reports)

    selection = input(
        "Enter report number: "
    ).strip()

    if re.fullmatch(
        r"[0-9]+",
        selection,
    ) is None:
        print("Invalid report selection.")
        return

    try:
        report_number = int(selection)
    except ValueError:
        print("Invalid report selection.")
        return

    if not 1 <= report_number <= len(reports):
        print("Invalid report selection.")
        return

    selected_report = reports[
        report_number - 1
    ]

    report = get_report_details(
        selected_report.filename,
        reports_directory,
    )

    if report is None:
        print(
            "The selected report is no longer available."
        )
        return

    report_type = REPORT_TYPE_LABELS[
        report.report_type
    ]

    generated = _format_timestamp(
        report.generated_at
    )

    print()
    print("Report Details")
    print("-" * 65)
    print(f"Filename: {report.filename}")
    print(f"Report type: {report_type}")
    print(f"Generated: {generated}")
    print(f"Size: {report.size_bytes:,} bytes")
    print("Access mode: Read-only metadata")
    print()
    print("Report contents were not opened.")


def _view_recent_reports(
    reports_directory: str | Path,
) -> None:
    """Display the most recently generated reports."""
    print()
    print("Most Recent Reports")
    print("-" * 65)

    selection = input(
        f"Number of reports "
        f"[default: {DEFAULT_RECENT_REPORT_LIMIT}]: "
    ).strip()

    if not selection:
        limit = DEFAULT_RECENT_REPORT_LIMIT
    else:
        if re.fullmatch(
            r"[0-9]+",
            selection,
        ) is None:
            print("Invalid report limit.")
            return

        try:
            limit = int(selection)
        except ValueError:
            print("Invalid report limit.")
            return

        if limit <= 0:
            print("Invalid report limit.")
            return

    reports = get_recent_reports(
        limit,
        reports_directory,
    )

    print()
    print(f"Requested report limit: {limit}")

    _display_report_list(reports)


def run_reporting_dashboard(
    reports_directory: str | Path = DEFAULT_REPORTS_DIRECTORY,
) -> None:
    """Run the interactive read-only reporting dashboard.

    All report operations are delegated to the existing
    inventory and reporting services.

    No report contents are opened, modified, or deleted.

    EOF and keyboard interruptions return control to
    the calling application.
    """
    actions = {
        "1": _view_report_summary,
        "2": _list_all_reports,
        "3": _filter_by_type,
        "4": _filter_by_date_range,
        "5": _view_report_details,
        "6": _view_recent_reports,
    }

    try:
        while True:
            _display_menu()

            selection = input(
                "Enter your selection: "
            ).strip()

            if selection == "7":
                print("Returning to main menu.")
                return

            action = actions.get(selection)

            if action is None:
                print(
                    "Invalid selection. "
                    "Please choose 1 through 7."
                )
                continue

            try:
                action(reports_directory)
            except (OSError, ValueError, TypeError) as error:
                print(
                    "Unable to retrieve reports "
                    f"({type(error).__name__})."
                )
                print(
                    "Verify the local reports directory "
                    "before retrying."
                )

            input(
                "\nPress Enter to return to "
                "the Reporting Dashboard..."
            )

    except (EOFError, KeyboardInterrupt):
        print()
        print("Returning to main menu.")
