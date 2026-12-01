
"""Tests for read-only individual report metadata retrieval."""

from datetime import UTC, datetime

import pytest

from src.report_inventory import ReportType
from src.reporting_dashboard import get_report_details

REPORT_FILENAME = "audit_events_20261124_150000_123456.csv"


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


@pytest.mark.parametrize(
    ("filename", "expected_type"),
    [
        (
            "audit_events_20261124_150000_000000.csv",
            ReportType.AUDIT_EVENTS,
        ),
        (
            "audit_summary_20261124_150000_000000.csv",
            ReportType.AUDIT_SUMMARY,
        ),
        (
            "audit_group_approval_20261124_150000_000000.csv",
            ReportType.GROUP_APPROVAL,
        ),
    ],
)
def test_get_report_details_by_category(
    reports_dir,
    filename,
    expected_type,
):
    create_report(reports_dir, filename)

    report = get_report_details(
        filename,
        reports_dir,
    )

    assert report is not None
    assert report.filename == filename
    assert report.report_type == expected_type


def test_report_details_preserve_filename(reports_dir):
    create_report(reports_dir, REPORT_FILENAME)

    report = get_report_details(
        REPORT_FILENAME,
        reports_dir,
    )

    assert report.filename == REPORT_FILENAME


def test_report_details_preserve_path(reports_dir):
    path = create_report(
        reports_dir,
        REPORT_FILENAME,
    )

    report = get_report_details(
        REPORT_FILENAME,
        reports_dir,
    )

    assert report.path == path


def test_report_details_preserve_size(reports_dir):
    path = create_report(
        reports_dir,
        REPORT_FILENAME,
    )

    report = get_report_details(
        REPORT_FILENAME,
        reports_dir,
    )

    assert report.size_bytes == path.stat().st_size


def test_report_details_preserve_utc_timestamp(
    reports_dir,
):
    create_report(reports_dir, REPORT_FILENAME)

    report = get_report_details(
        REPORT_FILENAME,
        reports_dir,
    )

    assert report.generated_at == datetime(
        2026,
        11,
        24,
        15,
        0,
        0,
        123456,
        tzinfo=UTC,
    )

    assert report.generated_at.tzinfo is UTC


def test_report_details_select_exact_report(reports_dir):
    filenames = [
        REPORT_FILENAME,
        "audit_events_20261124_160000_000000.csv",
        "audit_summary_20261124_150000_123456.csv",
    ]

    for filename in filenames:
        create_report(reports_dir, filename)

    report = get_report_details(
        REPORT_FILENAME,
        reports_dir,
    )

    assert report.filename == REPORT_FILENAME


def test_report_details_missing_report(reports_dir):
    report = get_report_details(
        REPORT_FILENAME,
        reports_dir,
    )

    assert report is None


def test_report_details_missing_directory(tmp_path):
    directory = tmp_path / "reports"

    report = get_report_details(
        REPORT_FILENAME,
        directory,
    )

    assert report is None
    assert not directory.exists()


def test_report_details_exclude_unrecognized_file(
    reports_dir,
):
    filename = "employees.csv"

    create_report(reports_dir, filename)

    report = get_report_details(
        filename,
        reports_dir,
    )

    assert report is None


def test_report_details_exclude_nested_report(
    reports_dir,
):
    nested = reports_dir / "archive"
    nested.mkdir()

    create_report(nested, REPORT_FILENAME)

    report = get_report_details(
        REPORT_FILENAME,
        reports_dir,
    )

    assert report is None


def test_report_details_exclude_directory(
    reports_dir,
):
    directory = reports_dir / REPORT_FILENAME
    directory.mkdir()

    report = get_report_details(
        REPORT_FILENAME,
        reports_dir,
    )

    assert report is None


def test_report_details_require_exact_case(
    reports_dir,
):
    create_report(reports_dir, REPORT_FILENAME)

    report = get_report_details(
        REPORT_FILENAME.upper(),
        reports_dir,
    )

    assert report is None


@pytest.mark.parametrize(
    "invalid_filename",
    [
        None,
        123,
        True,
        False,
        [],
        {},
        5.0,
    ],
)
def test_invalid_filename_type_is_rejected(
    reports_dir,
    invalid_filename,
):
    with pytest.raises(TypeError):
        get_report_details(
            invalid_filename,
            reports_dir,
        )


@pytest.mark.parametrize(
    "invalid_filename",
    [
        "",
        " ",
        "\t",
        "\n",
    ],
)
def test_blank_filename_is_rejected(
    reports_dir,
    invalid_filename,
):
    with pytest.raises(ValueError):
        get_report_details(
            invalid_filename,
            reports_dir,
        )


@pytest.mark.parametrize(
    "invalid_filename",
    [
        "../audit_events_20261124_150000_123456.csv",
        "..\\audit_events_20261124_150000_123456.csv",
        "archive/audit_events_20261124_150000_123456.csv",
        "archive\\audit_events_20261124_150000_123456.csv",
        "/tmp/audit_events_20261124_150000_123456.csv",
        "C:\\reports\\audit_events_20261124_150000_123456.csv",
        "C:audit_events_20261124_150000_123456.csv",
        "\\\\server\\reports\\report.csv",
        ".",
        "..",
        "report.csv:alternate_stream",
        "report\x00.csv",
    ],
)
def test_unsafe_filename_is_rejected(
    reports_dir,
    invalid_filename,
):
    with pytest.raises(ValueError):
        get_report_details(
            invalid_filename,
            reports_dir,
        )


def test_report_details_reject_absolute_path(
    reports_dir,
):
    path = create_report(
        reports_dir,
        REPORT_FILENAME,
    )

    with pytest.raises(ValueError):
        get_report_details(
            str(path.resolve()),
            reports_dir,
        )


def test_report_details_do_not_modify_file(
    reports_dir,
):
    path = create_report(
        reports_dir,
        REPORT_FILENAME,
    )

    original_content = path.read_bytes()
    original_modified_at = path.stat().st_mtime_ns

    get_report_details(
        REPORT_FILENAME,
        reports_dir,
    )

    assert path.read_bytes() == original_content
    assert path.stat().st_mtime_ns == original_modified_at


def test_report_details_do_not_open_contents(
    reports_dir,
    monkeypatch,
):
    create_report(reports_dir, REPORT_FILENAME)

    def forbidden_open(*args, **kwargs):
        pytest.fail("Report contents must not be opened.")

    monkeypatch.setattr(
        "pathlib.Path.open",
        forbidden_open,
    )

    report = get_report_details(
        REPORT_FILENAME,
        reports_dir,
    )

    assert report is not None


def test_report_details_reject_non_directory_path(
    tmp_path,
):
    path = create_report(tmp_path, "reports")

    with pytest.raises(NotADirectoryError):
        get_report_details(
            REPORT_FILENAME,
            path,
        )


def test_report_details_validate_before_discovery(
    reports_dir,
    monkeypatch,
):
    def forbidden_discovery(*args, **kwargs):
        pytest.fail(
            "Invalid input must be rejected before discovery."
        )

    monkeypatch.setattr(
        "src.reporting_dashboard.discover_reports",
        forbidden_discovery,
    )

    with pytest.raises(ValueError):
        get_report_details(
            "../report.csv",
            reports_dir,
        )
