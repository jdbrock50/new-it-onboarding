
"""Tests for read-only reporting dashboard filters."""

import pytest

from src.report_inventory import ReportType
from src.reporting_dashboard import filter_reports_by_type


@pytest.fixture
def reports_dir(tmp_path):
    """Create an isolated reports directory."""
    directory = tmp_path / "reports"
    directory.mkdir()
    return directory


def create_report(
    directory,
    filename,
    content="fictional,data\n",
):
    """Create a fictional CSV report for testing."""
    path = directory / filename
    path.write_text(content, encoding="utf-8")
    return path


@pytest.fixture
def populated_reports(reports_dir):
    """Create fictional reports across all supported categories."""
    filenames = [
        "audit_events_20261120_100000_000000.csv",
        "audit_events_20261124_110000_000000.csv",
        "audit_events_20261122_120000_000000.csv",
        "audit_summary_20261121_130000_000000.csv",
        "audit_summary_20261123_140000_000000.csv",
        "audit_group_approval_20261124_150000_000000.csv",
    ]

    for filename in filenames:
        create_report(reports_dir, filename)

    return reports_dir


@pytest.mark.parametrize(
    ("report_type", "expected_count"),
    [
        (ReportType.AUDIT_EVENTS, 3),
        (ReportType.AUDIT_SUMMARY, 2),
        (ReportType.GROUP_APPROVAL, 1),
    ],
)
def test_filter_reports_by_category(
    populated_reports,
    report_type,
    expected_count,
):
    reports = filter_reports_by_type(
        report_type,
        populated_reports,
    )

    assert len(reports) == expected_count

    assert all(
        report.report_type == report_type
        for report in reports
    )


def test_filtered_reports_sorted_newest_first(
    populated_reports,
):
    reports = filter_reports_by_type(
        ReportType.AUDIT_EVENTS,
        populated_reports,
    )

    assert [report.filename for report in reports] == [
        "audit_events_20261124_110000_000000.csv",
        "audit_events_20261122_120000_000000.csv",
        "audit_events_20261120_100000_000000.csv",
    ]


def test_filter_empty_directory(reports_dir):
    reports = filter_reports_by_type(
        ReportType.AUDIT_EVENTS,
        reports_dir,
    )

    assert reports == []


def test_filter_missing_directory(tmp_path):
    directory = tmp_path / "reports"

    reports = filter_reports_by_type(
        ReportType.AUDIT_EVENTS,
        directory,
    )

    assert reports == []
    assert not directory.exists()


def test_filter_category_without_matches(reports_dir):
    create_report(
        reports_dir,
        "audit_summary_20261124_150000_000000.csv",
    )

    reports = filter_reports_by_type(
        ReportType.GROUP_APPROVAL,
        reports_dir,
    )

    assert reports == []


@pytest.mark.parametrize(
    "invalid_type",
    [
        "unknown",
        "audit_events",
        "",
        None,
        123,
        True,
    ],
)
def test_invalid_report_type_is_rejected(
    populated_reports,
    invalid_type,
):
    with pytest.raises(TypeError):
        filter_reports_by_type(
            invalid_type,
            populated_reports,
        )


def test_filter_excludes_unrecognized_files(
    populated_reports,
):
    create_report(
        populated_reports,
        "audit_events_invalid.csv",
    )

    create_report(
        populated_reports,
        "employees.csv",
    )

    reports = filter_reports_by_type(
        ReportType.AUDIT_EVENTS,
        populated_reports,
    )

    assert len(reports) == 3


def test_filter_excludes_nested_reports(
    populated_reports,
):
    nested = populated_reports / "archive"
    nested.mkdir()

    create_report(
        nested,
        "audit_events_20261124_160000_000000.csv",
    )

    reports = filter_reports_by_type(
        ReportType.AUDIT_EVENTS,
        populated_reports,
    )

    assert len(reports) == 3


def test_filter_preserves_report_metadata(reports_dir):
    filename = "audit_events_20261124_150000_000000.csv"

    path = create_report(
        reports_dir,
        filename,
    )

    reports = filter_reports_by_type(
        ReportType.AUDIT_EVENTS,
        reports_dir,
    )

    assert len(reports) == 1
    assert reports[0].filename == filename
    assert reports[0].path == path
    assert reports[0].size_bytes == path.stat().st_size


def test_filter_does_not_modify_reports(populated_reports):
    original_files = {
        path.name: (
            path.read_bytes(),
            path.stat().st_mtime_ns,
        )
        for path in populated_reports.iterdir()
    }

    for report_type in ReportType:
        filter_reports_by_type(
            report_type,
            populated_reports,
        )

    current_files = {
        path.name: (
            path.read_bytes(),
            path.stat().st_mtime_ns,
        )
        for path in populated_reports.iterdir()
    }

    assert current_files == original_files


def test_filter_rejects_non_directory_path(tmp_path):
    path = create_report(tmp_path, "reports")

    with pytest.raises(NotADirectoryError):
        filter_reports_by_type(
            ReportType.AUDIT_EVENTS,
            path,
        )
