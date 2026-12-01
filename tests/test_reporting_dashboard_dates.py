
"""Tests for read-only report date range filtering."""

from datetime import UTC, date, datetime

import pytest

from src.reporting_dashboard import filter_reports_by_date_range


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
    """Create fictional reports across multiple UTC dates."""
    filenames = [
        "audit_events_20261119_235959_999999.csv",
        "audit_events_20261120_000000_000000.csv",
        "audit_summary_20261121_120000_000000.csv",
        "audit_group_approval_20261122_150000_000000.csv",
        "audit_events_20261123_235959_999999.csv",
        "audit_summary_20261124_000000_000000.csv",
    ]

    for filename in filenames:
        create_report(reports_dir, filename)

    return reports_dir


def test_filter_reports_within_date_range(populated_reports):
    reports = filter_reports_by_date_range(
        date(2026, 11, 20),
        date(2026, 11, 23),
        populated_reports,
    )

    assert len(reports) == 4


def test_start_date_is_inclusive(populated_reports):
    reports = filter_reports_by_date_range(
        date(2026, 11, 20),
        date(2026, 11, 22),
        populated_reports,
    )

    assert any(
        report.filename
        == "audit_events_20261120_000000_000000.csv"
        for report in reports
    )


def test_end_date_is_inclusive(populated_reports):
    reports = filter_reports_by_date_range(
        date(2026, 11, 21),
        date(2026, 11, 23),
        populated_reports,
    )

    assert any(
        report.filename
        == "audit_events_20261123_235959_999999.csv"
        for report in reports
    )


def test_reports_outside_date_range_are_excluded(
    populated_reports,
):
    reports = filter_reports_by_date_range(
        date(2026, 11, 20),
        date(2026, 11, 23),
        populated_reports,
    )

    filenames = {
        report.filename
        for report in reports
    }

    assert (
        "audit_events_20261119_235959_999999.csv"
        not in filenames
    )

    assert (
        "audit_summary_20261124_000000_000000.csv"
        not in filenames
    )


def test_single_day_date_range(populated_reports):
    reports = filter_reports_by_date_range(
        date(2026, 11, 21),
        date(2026, 11, 21),
        populated_reports,
    )

    assert len(reports) == 1

    assert reports[0].filename == (
        "audit_summary_20261121_120000_000000.csv"
    )


def test_date_range_without_matches(populated_reports):
    reports = filter_reports_by_date_range(
        date(2026, 10, 1),
        date(2026, 10, 31),
        populated_reports,
    )

    assert reports == []


def test_date_range_results_sorted_newest_first(
    populated_reports,
):
    reports = filter_reports_by_date_range(
        date(2026, 11, 20),
        date(2026, 11, 23),
        populated_reports,
    )

    assert [report.filename for report in reports] == [
        "audit_events_20261123_235959_999999.csv",
        "audit_group_approval_20261122_150000_000000.csv",
        "audit_summary_20261121_120000_000000.csv",
        "audit_events_20261120_000000_000000.csv",
    ]


def test_reversed_date_range_is_rejected(
    populated_reports,
):
    with pytest.raises(ValueError):
        filter_reports_by_date_range(
            date(2026, 11, 24),
            date(2026, 11, 20),
            populated_reports,
        )


@pytest.mark.parametrize(
    "invalid_date",
    [
        "2026-11-20",
        "",
        None,
        123,
        True,
        datetime(2026, 11, 20, 12, 0, tzinfo=UTC),
    ],
)
def test_invalid_start_date_is_rejected(
    populated_reports,
    invalid_date,
):
    with pytest.raises(TypeError):
        filter_reports_by_date_range(
            invalid_date,
            date(2026, 11, 24),
            populated_reports,
        )


@pytest.mark.parametrize(
    "invalid_date",
    [
        "2026-11-24",
        "",
        None,
        123,
        True,
        datetime(2026, 11, 24, 12, 0, tzinfo=UTC),
    ],
)
def test_invalid_end_date_is_rejected(
    populated_reports,
    invalid_date,
):
    with pytest.raises(TypeError):
        filter_reports_by_date_range(
            date(2026, 11, 20),
            invalid_date,
            populated_reports,
        )


def test_date_filter_empty_directory(reports_dir):
    reports = filter_reports_by_date_range(
        date(2026, 11, 20),
        date(2026, 11, 24),
        reports_dir,
    )

    assert reports == []


def test_date_filter_missing_directory(tmp_path):
    directory = tmp_path / "reports"

    reports = filter_reports_by_date_range(
        date(2026, 11, 20),
        date(2026, 11, 24),
        directory,
    )

    assert reports == []
    assert not directory.exists()


def test_date_filter_excludes_unrecognized_files(
    populated_reports,
):
    create_report(
        populated_reports,
        "audit_unknown_20261121_120000_000000.csv",
    )

    create_report(
        populated_reports,
        "employees.csv",
    )

    reports = filter_reports_by_date_range(
        date(2026, 11, 20),
        date(2026, 11, 23),
        populated_reports,
    )

    assert len(reports) == 4


def test_date_filter_excludes_nested_reports(
    populated_reports,
):
    nested = populated_reports / "archive"
    nested.mkdir()

    create_report(
        nested,
        "audit_events_20261121_160000_000000.csv",
    )

    reports = filter_reports_by_date_range(
        date(2026, 11, 20),
        date(2026, 11, 23),
        populated_reports,
    )

    assert len(reports) == 4


def test_date_filter_preserves_report_metadata(
    reports_dir,
):
    filename = "audit_events_20261124_150000_000000.csv"

    path = create_report(
        reports_dir,
        filename,
    )

    reports = filter_reports_by_date_range(
        date(2026, 11, 24),
        date(2026, 11, 24),
        reports_dir,
    )

    assert len(reports) == 1
    assert reports[0].filename == filename
    assert reports[0].path == path
    assert reports[0].size_bytes == path.stat().st_size


def test_date_filter_does_not_modify_reports(
    populated_reports,
):
    original_files = {
        path.name: (
            path.read_bytes(),
            path.stat().st_mtime_ns,
        )
        for path in populated_reports.iterdir()
    }

    filter_reports_by_date_range(
        date(2026, 11, 20),
        date(2026, 11, 24),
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


def test_date_filter_rejects_non_directory_path(tmp_path):
    path = create_report(tmp_path, "reports")

    with pytest.raises(NotADirectoryError):
        filter_reports_by_date_range(
            date(2026, 11, 20),
            date(2026, 11, 24),
            path,
        )


def test_date_filter_supports_full_calendar_range(
    populated_reports,
):
    reports = filter_reports_by_date_range(
        date.min,
        date.max,
        populated_reports,
    )

    assert len(reports) == 6
