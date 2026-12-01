"""Read-only summary and analysis of locally generated reports."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from types import MappingProxyType

from src.report_inventory import (
    DEFAULT_REPORTS_DIRECTORY,
    ReportFile,
    ReportType,
    discover_reports,
)

DEFAULT_RECENT_REPORT_LIMIT = 10


@dataclass(frozen=True, slots=True)
class ReportSummary:
    """Immutable summary of the available report inventory."""

    total_reports: int
    total_size_bytes: int
    count_by_type: Mapping[ReportType, int]
    oldest_report_at: datetime | None
    newest_report_at: datetime | None


def generate_report_summary(
    reports_directory: str | Path = DEFAULT_REPORTS_DIRECTORY,
) -> ReportSummary:
    """Generate a read-only summary of existing CSV reports."""
    reports = discover_reports(reports_directory)

    count_by_type = {
        report_type: 0
        for report_type in ReportType
    }

    total_size_bytes = 0

    for report in reports:
        count_by_type[report.report_type] += 1
        total_size_bytes += report.size_bytes

    oldest_report_at = (
        min(report.generated_at for report in reports)
        if reports
        else None
    )

    newest_report_at = (
        max(report.generated_at for report in reports)
        if reports
        else None
    )

    return ReportSummary(
        total_reports=len(reports),
        total_size_bytes=total_size_bytes,
        count_by_type=MappingProxyType(count_by_type),
        oldest_report_at=oldest_report_at,
        newest_report_at=newest_report_at,
    )


def filter_reports_by_type(
    report_type: ReportType,
    reports_directory: str | Path = DEFAULT_REPORTS_DIRECTORY,
) -> list[ReportFile]:
    """Return reports belonging to the requested category."""
    if not isinstance(report_type, ReportType):
        raise TypeError(
            "report_type must be a ReportType enumeration member."
        )

    reports = discover_reports(reports_directory)

    return [
        report
        for report in reports
        if report.report_type == report_type
    ]


def filter_reports_by_date_range(
    start_date: date,
    end_date: date,
    reports_directory: str | Path = DEFAULT_REPORTS_DIRECTORY,
) -> list[ReportFile]:
    """Return reports within an inclusive UTC date range."""
    if not isinstance(start_date, date) or isinstance(
        start_date, datetime
    ):
        raise TypeError(
            "start_date must be a date object, not a datetime."
        )

    if not isinstance(end_date, date) or isinstance(
        end_date, datetime
    ):
        raise TypeError(
            "end_date must be a date object, not a datetime."
        )

    if start_date > end_date:
        raise ValueError(
            "start_date must not be later than end_date."
        )

    reports = discover_reports(reports_directory)

    return [
        report
        for report in reports
        if start_date <= report.generated_at.date() <= end_date
    ]


def get_recent_reports(
    limit: int = DEFAULT_RECENT_REPORT_LIMIT,
    reports_directory: str | Path = DEFAULT_REPORTS_DIRECTORY,
) -> list[ReportFile]:
    """Return the most recently generated reports."""
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise TypeError(
            "limit must be a positive integer."
        )

    if limit <= 0:
        raise ValueError(
            "limit must be greater than zero."
        )

    reports = discover_reports(reports_directory)

    return reports[:limit]


def get_report_details(
    filename: str,
    reports_directory: str | Path = DEFAULT_REPORTS_DIRECTORY,
) -> ReportFile | None:
    """Return immutable metadata for an individual report.

    Only exact, case-sensitive filename matches are accepted.
    Unsafe filenames are rejected before filesystem discovery.

    Missing or unsupported reports return None.

    Report contents are not opened or modified.
    """
    if not isinstance(filename, str):
        raise TypeError(
            "filename must be a string."
        )

    if not filename.strip():
        raise ValueError(
            "filename must not be empty."
        )

    if (
        filename in {".", ".."}
        or any(
            character in filename
            for character in ("/", "\\", ":")
        )
        or any(
            ord(character) < 32 or ord(character) == 127
            for character in filename
        )
    ):
        raise ValueError(
            "filename must be a safe filename, not a path."
        )

    reports = discover_reports(reports_directory)

    for report in reports:
        if report.filename == filename:
            return report

    return None
