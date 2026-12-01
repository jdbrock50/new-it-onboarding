
"""Tests for read-only recent report retrieval."""

import pytest

from src.reporting_dashboard import get_recent_reports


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
    """Create fictional reports across multiple categories."""
    filenames = [
        "audit_events_20261120_100000_000000.csv",
        "audit_summary_20261121_110000_000000.csv",
        "audit_group_approval_20261122_120000_000000.csv",
        "audit_events_20261123_130000_000000.csv",
        "audit_summary_20261124_140000_000000.csv",
        "audit_group_approval_20261124_150000_000000.csv",
    ]

    for filename in filenames:
        create_report(reports_dir, filename)

    return reports_dir


def test_default_recent_report_limit(reports_dir):
    for day in range(1, 13):
        create_report(
            reports_dir,
            f"audit_events_202611{day:02d}_120000_000000.csv",
        )

    reports = get_recent_reports(
        reports_directory=reports_dir,
    )

    assert len(reports) == 10

    assert reports[0].filename == (
        "audit_events_20261112_120000_000000.csv"
    )

    assert reports[-1].filename == (
        "audit_events_20261103_120000_000000.csv"
    )


@pytest.mark.parametrize("limit", [1, 2, 3, 5, 6])
def test_custom_recent_report_limit(
    populated_reports,
    limit,
):
    reports = get_recent_reports(
        limit=limit,
        reports_directory=populated_reports,
    )

    assert len(reports) == limit


def test_recent_reports_sorted_newest_first(
    populated_reports,
):
    reports = get_recent_reports(
        limit=3,
        reports_directory=populated_reports,
    )

    assert [report.filename for report in reports] == [
        "audit_group_approval_20261124_150000_000000.csv",
        "audit_summary_20261124_140000_000000.csv",
        "audit_events_20261123_130000_000000.csv",
    ]


def test_limit_larger_than_inventory(
    populated_reports,
):
    reports = get_recent_reports(
        limit=100,
        reports_directory=populated_reports,
    )

    assert len(reports) == 6


def test_recent_reports_include_all_categories(
    populated_reports,
):
    reports = get_recent_reports(
        limit=6,
        reports_directory=populated_reports,
    )

    categories = {
        report.report_type.value
        for report in reports
    }

    assert categories == {
        "audit_events",
        "audit_summary",
        "audit_group_approval",
    }


@pytest.mark.parametrize("invalid_limit", [0, -1, -100])
def test_non_positive_limit_is_rejected(
    populated_reports,
    invalid_limit,
):
    with pytest.raises(ValueError):
        get_recent_reports(
            limit=invalid_limit,
            reports_directory=populated_reports,
        )


@pytest.mark.parametrize(
    "invalid_limit",
    [
        None,
        "",
        "5",
        5.0,
        True,
        False,
        [],
        {},
    ],
)
def test_invalid_limit_type_is_rejected(
    populated_reports,
    invalid_limit,
):
    with pytest.raises(TypeError):
        get_recent_reports(
            limit=invalid_limit,
            reports_directory=populated_reports,
        )


def test_recent_reports_empty_directory(reports_dir):
    reports = get_recent_reports(
        reports_directory=reports_dir,
    )

    assert reports == []


def test_recent_reports_missing_directory(tmp_path):
    directory = tmp_path / "reports"

    reports = get_recent_reports(
        reports_directory=directory,
    )

    assert reports == []
    assert not directory.exists()


def test_recent_reports_exclude_unrecognized_files(
    populated_reports,
):
    create_report(
        populated_reports,
        "audit_unknown_20261130_150000_000000.csv",
    )

    create_report(
        populated_reports,
        "employees.csv",
    )

    reports = get_recent_reports(
        limit=100,
        reports_directory=populated_reports,
    )

    assert len(reports) == 6


def test_recent_reports_exclude_nested_reports(
    populated_reports,
):
    nested = populated_reports / "archive"
    nested.mkdir()

    create_report(
        nested,
        "audit_events_20261130_150000_000000.csv",
    )

    reports = get_recent_reports(
        limit=100,
        reports_directory=populated_reports,
    )

    assert len(reports) == 6


def test_recent_reports_preserve_metadata(reports_dir):
    filename = "audit_events_20261124_150000_000000.csv"

    path = create_report(
        reports_dir,
        filename,
    )

    reports = get_recent_reports(
        limit=1,
        reports_directory=reports_dir,
    )

    assert len(reports) == 1
    assert reports[0].filename == filename
    assert reports[0].path == path
    assert reports[0].size_bytes == path.stat().st_size


def test_recent_reports_do_not_modify_files(
    populated_reports,
):
    original_files = {
        path.name: (
            path.read_bytes(),
            path.stat().st_mtime_ns,
        )
        for path in populated_reports.iterdir()
    }

    get_recent_reports(
        limit=3,
        reports_directory=populated_reports,
    )

    current_files = {
        path.name: (
            path.read_bytes(),
            path.stat().st_mtime_ns,
        )
        for path in populated_reports.iterdir()
    }

    assert current_files == original_files


def test_recent_reports_reject_non_directory_path(
    tmp_path,
):
    path = create_report(tmp_path, "reports")

    with pytest.raises(NotADirectoryError):
        get_recent_reports(
            reports_directory=path,
        )


def test_recent_reports_deterministic_timestamp_ties(
    reports_dir,
):
    filenames = [
        "audit_events_20261124_150000_000000.csv",
        "audit_summary_20261124_150000_000000.csv",
        "audit_group_approval_20261124_150000_000000.csv",
    ]

    for filename in filenames:
        create_report(reports_dir, filename)

    reports = get_recent_reports(
        limit=3,
        reports_directory=reports_dir,
    )

    assert [
        report.filename
        for report in reports
    ] == sorted(filenames, reverse=True)


def test_recent_reports_do_not_open_report_contents(
    populated_reports,
    monkeypatch,
):
    def forbidden_open(*args, **kwargs):
        pytest.fail("Report contents must not be opened.")

    monkeypatch.setattr(
        "pathlib.Path.open",
        forbidden_open,
    )

    reports = get_recent_reports(
        limit=3,
        reports_directory=populated_reports,
    )

    assert len(reports) == 3
