
"""Tests for the read-only reporting dashboard console."""

from pathlib import Path

import pytest

from src.console_reporting_dashboard import (
    run_reporting_dashboard,
)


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
    """Create a fictional report for console testing."""
    path = directory / filename
    path.write_text(content, encoding="utf-8")
    return path


@pytest.fixture
def populated_reports(reports_dir):
    """Create reports from all supported categories."""
    filenames = [
        "audit_events_20261120_100000_000000.csv",
        "audit_summary_20261121_110000_000000.csv",
        "audit_group_approval_20261122_120000_000000.csv",
        "audit_events_20261123_130000_000000.csv",
        "audit_summary_20261124_140000_000000.csv",
    ]

    for filename in filenames:
        create_report(reports_dir, filename)

    return reports_dir


def run_console(
    monkeypatch,
    reports_directory,
    responses,
):
    """Run the dashboard with simulated user input."""
    answers = iter(responses)

    monkeypatch.setattr(
        "builtins.input",
        lambda prompt="": next(answers),
    )

    run_reporting_dashboard(
        reports_directory=reports_directory,
    )


def test_dashboard_displays_menu(
    reports_dir,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        reports_dir,
        ["7"],
    )

    output = capsys.readouterr().out

    assert "Reporting Dashboard" in output
    assert "View Report Summary" in output
    assert "List All Reports" in output
    assert "Filter Reports by Type" in output
    assert "Filter Reports by Date Range" in output
    assert "View Report Details" in output
    assert "View Most Recent Reports" in output
    assert "Return to Main Menu" in output


def test_dashboard_returns_to_main_menu(
    reports_dir,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        reports_dir,
        ["7"],
    )

    output = capsys.readouterr().out

    assert "Returning to main menu" in output


@pytest.mark.parametrize(
    "invalid_choice",
    [
        "",
        "0",
        "8",
        "-1",
        "abc",
        "1.5",
    ],
)
def test_dashboard_rejects_invalid_menu_choice(
    reports_dir,
    monkeypatch,
    capsys,
    invalid_choice,
):
    run_console(
        monkeypatch,
        reports_dir,
        [invalid_choice, "7"],
    )

    output = capsys.readouterr().out

    assert "Invalid selection" in output


def test_dashboard_accepts_surrounding_whitespace(
    reports_dir,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        reports_dir,
        [" 7 "],
    )

    output = capsys.readouterr().out

    assert "Returning to main menu" in output


def test_dashboard_displays_report_summary(
    populated_reports,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        populated_reports,
        ["1", "", "7"],
    )

    output = capsys.readouterr().out

    assert "Report Summary" in output
    assert "Total reports: 5" in output
    assert "Audit Events: 2" in output
    assert "Audit Summary: 2" in output
    assert "Group Approval: 1" in output
    assert "UTC" in output


def test_dashboard_summary_empty_directory(
    reports_dir,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        reports_dir,
        ["1", "", "7"],
    )

    output = capsys.readouterr().out

    assert "Total reports: 0" in output
    assert "Audit Events: 0" in output
    assert "Audit Summary: 0" in output
    assert "Group Approval: 0" in output


def test_dashboard_summary_missing_directory(
    tmp_path,
    monkeypatch,
    capsys,
):
    directory = tmp_path / "missing_reports"

    run_console(
        monkeypatch,
        directory,
        ["1", "", "7"],
    )

    output = capsys.readouterr().out

    assert "Total reports: 0" in output
    assert not directory.exists()


def test_dashboard_lists_all_reports(
    populated_reports,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        populated_reports,
        ["2", "", "7"],
    )

    output = capsys.readouterr().out

    for path in populated_reports.iterdir():
        assert path.name in output


def test_dashboard_lists_reports_newest_first(
    populated_reports,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        populated_reports,
        ["2", "", "7"],
    )

    output = capsys.readouterr().out

    newest = (
        "audit_summary_20261124_140000_000000.csv"
    )

    oldest = (
        "audit_events_20261120_100000_000000.csv"
    )

    assert output.index(newest) < output.index(oldest)


def test_dashboard_lists_empty_directory(
    reports_dir,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        reports_dir,
        ["2", "", "7"],
    )

    output = capsys.readouterr().out

    assert "No reports found" in output


@pytest.mark.parametrize(
    ("selection", "expected_filename", "excluded_filename"),
    [
        (
            "1",
            "audit_events_20261120_100000_000000.csv",
            "audit_summary_20261121_110000_000000.csv",
        ),
        (
            "2",
            "audit_summary_20261121_110000_000000.csv",
            "audit_events_20261120_100000_000000.csv",
        ),
        (
            "3",
            "audit_group_approval_20261122_120000_000000.csv",
            "audit_events_20261120_100000_000000.csv",
        ),
    ],
)
def test_dashboard_filters_reports_by_type(
    populated_reports,
    monkeypatch,
    capsys,
    selection,
    expected_filename,
    excluded_filename,
):
    run_console(
        monkeypatch,
        populated_reports,
        ["3", selection, "", "7"],
    )

    output = capsys.readouterr().out

    assert expected_filename in output
    assert excluded_filename not in output


def test_dashboard_rejects_invalid_report_type(
    populated_reports,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        populated_reports,
        ["3", "9", "", "7"],
    )

    output = capsys.readouterr().out

    assert "Invalid report type" in output


def test_dashboard_filters_reports_by_date_range(
    populated_reports,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        populated_reports,
        [
            "4",
            "2026-11-21",
            "2026-11-23",
            "",
            "7",
        ],
    )

    output = capsys.readouterr().out

    assert (
        "audit_summary_20261121_110000_000000.csv"
        in output
    )

    assert (
        "audit_group_approval_20261122_120000_000000.csv"
        in output
    )

    assert (
        "audit_events_20261123_130000_000000.csv"
        in output
    )

    assert (
        "audit_events_20261120_100000_000000.csv"
        not in output
    )

    assert (
        "audit_summary_20261124_140000_000000.csv"
        not in output
    )


@pytest.mark.parametrize(
    "invalid_date",
    [
        "",
        "invalid",
        "11/24/2026",
        "2026-02-30",
        "2026-13-01",
        "20261124",
        "2026-W48-2",
    ],
)
def test_dashboard_rejects_invalid_start_date(
    populated_reports,
    monkeypatch,
    capsys,
    invalid_date,
):
    run_console(
        monkeypatch,
        populated_reports,
        ["4", invalid_date, "", "7"],
    )

    output = capsys.readouterr().out

    assert "Invalid date" in output


def test_dashboard_rejects_invalid_end_date(
    populated_reports,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        populated_reports,
        [
            "4",
            "2026-11-20",
            "invalid",
            "",
            "7",
        ],
    )

    output = capsys.readouterr().out

    assert "Invalid date" in output


def test_dashboard_rejects_reversed_date_range(
    populated_reports,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        populated_reports,
        [
            "4",
            "2026-11-24",
            "2026-11-20",
            "",
            "7",
        ],
    )

    output = capsys.readouterr().out

    assert "Start date must not be later" in output


def test_dashboard_displays_individual_report_details(
    populated_reports,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        populated_reports,
        ["5", "1", "", "7"],
    )

    output = capsys.readouterr().out

    assert "Report Details" in output
    assert "Filename:" in output
    assert "Report type:" in output
    assert "Generated:" in output
    assert "Size:" in output
    assert "UTC" in output

    assert (
        "audit_summary_20261124_140000_000000.csv"
        in output
    )


@pytest.mark.parametrize(
    "invalid_selection",
    [
        "",
        "0",
        "-1",
        "99",
        "abc",
        "../report.csv",
    ],
)
def test_dashboard_rejects_invalid_report_selection(
    populated_reports,
    monkeypatch,
    capsys,
    invalid_selection,
):
    run_console(
        monkeypatch,
        populated_reports,
        ["5", invalid_selection, "", "7"],
    )

    output = capsys.readouterr().out

    assert "Invalid report selection" in output


def test_dashboard_details_empty_directory(
    reports_dir,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        reports_dir,
        ["5", "", "7"],
    )

    output = capsys.readouterr().out

    assert "No reports found" in output


def test_dashboard_displays_recent_reports_default(
    populated_reports,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        populated_reports,
        ["6", "", "", "7"],
    )

    output = capsys.readouterr().out

    assert "Most Recent Reports" in output

    for path in populated_reports.iterdir():
        assert path.name in output


def test_dashboard_displays_custom_recent_limit(
    populated_reports,
    monkeypatch,
    capsys,
):
    run_console(
        monkeypatch,
        populated_reports,
        ["6", "2", "", "7"],
    )

    output = capsys.readouterr().out

    assert (
        "audit_summary_20261124_140000_000000.csv"
        in output
    )

    assert (
        "audit_events_20261123_130000_000000.csv"
        in output
    )

    assert (
        "audit_group_approval_20261122_120000_000000.csv"
        not in output
    )


@pytest.mark.parametrize(
    "invalid_limit",
    [
        "0",
        "-1",
        "abc",
        "1.5",
    ],
)
def test_dashboard_rejects_invalid_recent_limit(
    populated_reports,
    monkeypatch,
    capsys,
    invalid_limit,
):
    run_console(
        monkeypatch,
        populated_reports,
        ["6", invalid_limit, "", "7"],
    )

    output = capsys.readouterr().out

    assert "Invalid report limit" in output


def test_dashboard_handles_filesystem_error(
    tmp_path,
    monkeypatch,
    capsys,
):
    path = tmp_path / "reports"
    path.write_text("not a directory", encoding="utf-8")

    run_console(
        monkeypatch,
        path,
        ["1", "", "7"],
    )

    output = capsys.readouterr().out

    assert "Unable to retrieve reports" in output


def test_dashboard_does_not_modify_reports(
    populated_reports,
    monkeypatch,
):
    original_files = {
        path.name: (
            path.read_bytes(),
            path.stat().st_mtime_ns,
        )
        for path in populated_reports.iterdir()
    }

    run_console(
        monkeypatch,
        populated_reports,
        [
            "1", "",
            "2", "",
            "3", "1", "",
            "4", "2026-11-20", "2026-11-24", "",
            "5", "1", "",
            "6", "2", "",
            "7",
        ],
    )

    current_files = {
        path.name: (
            path.read_bytes(),
            path.stat().st_mtime_ns,
        )
        for path in populated_reports.iterdir()
    }

    assert current_files == original_files


def test_dashboard_does_not_open_report_contents(
    populated_reports,
    monkeypatch,
):
    def forbidden_open(*args, **kwargs):
        pytest.fail("Report contents must not be opened.")

    monkeypatch.setattr(
        Path,
        "open",
        forbidden_open,
    )

    run_console(
        monkeypatch,
        populated_reports,
        [
            "1", "",
            "2", "",
            "3", "1", "",
            "4", "2026-11-20", "2026-11-24", "",
            "5", "1", "",
            "6", "2", "",
            "7",
        ],
    )


def test_dashboard_handles_eof(
    reports_dir,
    monkeypatch,
):
    def raise_eof(prompt=""):
        raise EOFError

    monkeypatch.setattr(
        "builtins.input",
        raise_eof,
    )

    run_reporting_dashboard(
        reports_directory=reports_dir,
    )


def test_dashboard_handles_keyboard_interrupt(
    reports_dir,
    monkeypatch,
):
    def raise_interrupt(prompt=""):
        raise KeyboardInterrupt

    monkeypatch.setattr(
        "builtins.input",
        raise_interrupt,
    )

    run_reporting_dashboard(
        reports_directory=reports_dir,
    )
