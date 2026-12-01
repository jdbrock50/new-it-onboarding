
"""Tests for the read-only report inventory service."""

from datetime import UTC, datetime

import pytest

from src.report_inventory import ReportType, discover_reports


@pytest.fixture
def reports_dir(tmp_path):
    """Create an isolated reports directory."""
    directory = tmp_path / "reports"
    directory.mkdir()
    return directory


def create_report(directory, filename, content="metric,category,value\n"):
    """Create a fictional report for testing."""
    path = directory / filename
    path.write_text(content, encoding="utf-8")
    return path


def test_missing_reports_directory(tmp_path):
    directory = tmp_path / "reports"

    assert discover_reports(directory) == []
    assert not directory.exists()


def test_empty_reports_directory(reports_dir):
    assert discover_reports(reports_dir) == []


@pytest.mark.parametrize(
    ("prefix", "expected_type"),
    [
        ("audit_events", ReportType.AUDIT_EVENTS),
        ("audit_summary", ReportType.AUDIT_SUMMARY),
        ("audit_group_approval", ReportType.GROUP_APPROVAL),
    ],
)
def test_recognized_report_types(reports_dir, prefix, expected_type):
    create_report(
        reports_dir,
        f"{prefix}_20261124_150527_123456.csv",
    )

    reports = discover_reports(reports_dir)

    assert len(reports) == 1
    assert reports[0].report_type == expected_type


def test_report_metadata(reports_dir):
    filename = "audit_events_20261124_150527_123456.csv"
    path = create_report(reports_dir, filename)

    report = discover_reports(reports_dir)[0]

    assert report.filename == filename
    assert report.path == path
    assert report.size_bytes == path.stat().st_size
    assert report.generated_at == datetime(
        2026, 11, 24, 15, 5, 27, 123456, tzinfo=UTC
    )


def test_reports_sorted_newest_first(reports_dir):
    oldest = "audit_events_20261122_100000_000000.csv"
    middle = "audit_summary_20261123_100000_000000.csv"
    newest = "audit_group_approval_20261124_100000_000000.csv"

    for filename in (middle, oldest, newest):
        create_report(reports_dir, filename)

    reports = discover_reports(reports_dir)

    assert [report.filename for report in reports] == [
        newest,
        middle,
        oldest,
    ]


@pytest.mark.parametrize(
    "filename",
    [
        "notes.txt",
        "employees.csv",
        "audit_unknown_20261124_150527_123456.csv",
        "audit_events_invalid.csv",
        "audit_events_20261324_150527_123456.csv",
        "audit_events_20261131_150527_123456.csv",
        "audit_events_20261124_256000_123456.csv",
        "audit_events_20261124_150527_123456.json",
        "audit_events_20261124_150527_123456.csv.bak",
        "audit_events_20261124_150527_123.csv",
    ],
)
def test_unrecognized_or_invalid_files_are_ignored(
    reports_dir, filename
):
    create_report(reports_dir, filename)

    assert discover_reports(reports_dir) == []


def test_directories_are_not_reports(reports_dir):
    directory = (
        reports_dir / "audit_events_20261124_150527_123456.csv"
    )
    directory.mkdir()

    assert discover_reports(reports_dir) == []


def test_nested_reports_are_ignored(reports_dir):
    nested = reports_dir / "nested"
    nested.mkdir()

    create_report(
        nested,
        "audit_events_20261124_150527_123456.csv",
    )

    assert discover_reports(reports_dir) == []


def test_symbolic_links_are_ignored(reports_dir, tmp_path):
    target = create_report(tmp_path, "external.csv")
    link = (
        reports_dir / "audit_events_20261124_150527_123456.csv"
    )

    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("Symbolic links unavailable on this system.")

    assert discover_reports(reports_dir) == []


def test_symbolic_link_reports_directory_is_rejected(tmp_path):
    external = tmp_path / "external"
    external.mkdir()

    create_report(
        external,
        "audit_events_20261124_150527_123456.csv",
    )

    link = tmp_path / "reports"

    try:
        link.symlink_to(external, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Directory symbolic links unavailable.")

    with pytest.raises(ValueError):
        discover_reports(link)


def test_non_directory_path_is_rejected(tmp_path):
    path = create_report(tmp_path, "reports")

    with pytest.raises(NotADirectoryError):
        discover_reports(path)


def test_report_inventory_does_not_modify_files(reports_dir):
    path = create_report(
        reports_dir,
        "audit_events_20261124_150527_123456.csv",
        "timestamp,event_type,employee_email,details\n",
    )

    original_content = path.read_bytes()
    original_modified = path.stat().st_mtime_ns
    original_files = sorted(reports_dir.iterdir())

    discover_reports(reports_dir)
    discover_reports(reports_dir)

    assert path.read_bytes() == original_content
    assert path.stat().st_mtime_ns == original_modified
    assert sorted(reports_dir.iterdir()) == original_files
