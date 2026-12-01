
"""Tests for the read-only reporting dashboard summary service."""

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime

import pytest

from src.report_inventory import ReportType
from src.reporting_dashboard import generate_report_summary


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
    """Create a collection of fictional reports."""
    filenames = [
        "audit_events_20261120_100000_000000.csv",
        "audit_events_20261121_110000_000000.csv",
        "audit_summary_20261122_120000_000000.csv",
        "audit_summary_20261123_130000_000000.csv",
        "audit_group_approval_20261124_140000_000000.csv",
    ]

    for filename in filenames:
        create_report(reports_dir, filename)

    return reports_dir


def test_missing_reports_directory(tmp_path):
    directory = tmp_path / "reports"

    summary = generate_report_summary(directory)

    assert summary.total_reports == 0
    assert summary.total_size_bytes == 0
    assert summary.oldest_report_at is None
    assert summary.newest_report_at is None
    assert not directory.exists()


def test_empty_reports_directory(reports_dir):
    summary = generate_report_summary(reports_dir)

    assert summary.total_reports == 0
    assert summary.total_size_bytes == 0
    assert summary.oldest_report_at is None
    assert summary.newest_report_at is None


def test_empty_summary_contains_all_report_types(reports_dir):
    summary = generate_report_summary(reports_dir)

    assert summary.count_by_type == {
        ReportType.AUDIT_EVENTS: 0,
        ReportType.AUDIT_SUMMARY: 0,
        ReportType.GROUP_APPROVAL: 0,
    }


def test_total_report_count(populated_reports):
    summary = generate_report_summary(populated_reports)

    assert summary.total_reports == 5


@pytest.mark.parametrize(
    ("report_type", "expected_count"),
    [
        (ReportType.AUDIT_EVENTS, 2),
        (ReportType.AUDIT_SUMMARY, 2),
        (ReportType.GROUP_APPROVAL, 1),
    ],
)
def test_report_counts_by_type(
    populated_reports,
    report_type,
    expected_count,
):
    summary = generate_report_summary(populated_reports)

    assert summary.count_by_type[report_type] == expected_count


def test_total_report_storage(populated_reports):
    expected_size = sum(
        path.stat().st_size
        for path in populated_reports.iterdir()
    )

    summary = generate_report_summary(populated_reports)

    assert summary.total_size_bytes == expected_size


def test_oldest_report_timestamp(populated_reports):
    summary = generate_report_summary(populated_reports)

    assert summary.oldest_report_at == datetime(
        2026, 11, 20, 10, 0, 0, tzinfo=UTC
    )


def test_newest_report_timestamp(populated_reports):
    summary = generate_report_summary(populated_reports)

    assert summary.newest_report_at == datetime(
        2026, 11, 24, 14, 0, 0, tzinfo=UTC
    )


def test_single_report_summary(reports_dir):
    path = create_report(
        reports_dir,
        "audit_summary_20261124_150000_000000.csv",
    )

    summary = generate_report_summary(reports_dir)

    expected_timestamp = datetime(
        2026, 11, 24, 15, 0, 0, tzinfo=UTC
    )

    assert summary.total_reports == 1
    assert summary.total_size_bytes == path.stat().st_size
    assert summary.oldest_report_at == expected_timestamp
    assert summary.newest_report_at == expected_timestamp

    assert summary.count_by_type == {
        ReportType.AUDIT_EVENTS: 0,
        ReportType.AUDIT_SUMMARY: 1,
        ReportType.GROUP_APPROVAL: 0,
    }


def test_unrecognized_files_are_excluded(populated_reports):
    create_report(populated_reports, "employees.csv")
    create_report(populated_reports, "notes.txt")
    create_report(
        populated_reports,
        "audit_unknown_20261124_150000_000000.csv",
    )

    summary = generate_report_summary(populated_reports)

    assert summary.total_reports == 5


def test_nested_reports_are_excluded(populated_reports):
    nested = populated_reports / "archive"
    nested.mkdir()

    create_report(
        nested,
        "audit_events_20261124_160000_000000.csv",
    )

    summary = generate_report_summary(populated_reports)

    assert summary.total_reports == 5


def test_zero_byte_report_is_counted(reports_dir):
    create_report(
        reports_dir,
        "audit_events_20261124_150000_000000.csv",
        content="",
    )

    summary = generate_report_summary(reports_dir)

    assert summary.total_reports == 1
    assert summary.total_size_bytes == 0


def test_summary_is_immutable(populated_reports):
    summary = generate_report_summary(populated_reports)

    with pytest.raises(FrozenInstanceError):
        summary.total_reports = 100


def test_report_type_counts_are_immutable(populated_reports):
    summary = generate_report_summary(populated_reports)

    with pytest.raises(TypeError):
        summary.count_by_type[ReportType.AUDIT_EVENTS] = 100


def test_summary_does_not_modify_reports(populated_reports):
    original_files = {
        path.name: (
            path.read_bytes(),
            path.stat().st_mtime_ns,
        )
        for path in populated_reports.iterdir()
    }

    generate_report_summary(populated_reports)
    generate_report_summary(populated_reports)

    current_files = {
        path.name: (
            path.read_bytes(),
            path.stat().st_mtime_ns,
        )
        for path in populated_reports.iterdir()
    }

    assert current_files == original_files


def test_non_directory_path_is_rejected(tmp_path):
    path = create_report(tmp_path, "reports")

    with pytest.raises(NotADirectoryError):
        generate_report_summary(path)


def test_report_counts_match_total(populated_reports):
    summary = generate_report_summary(populated_reports)

    assert sum(summary.count_by_type.values()) == (
        summary.total_reports
    )
