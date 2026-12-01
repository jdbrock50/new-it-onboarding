
"""Security tests for read-only report inventory discovery."""

import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.report_inventory import discover_reports

REPORT_FILENAME = "audit_events_20261124_150527_123456.csv"
REPARSE_POINT = 0x400


@pytest.fixture
def reports_dir(tmp_path):
    """Create an isolated reports directory."""
    directory = tmp_path / "reports"
    directory.mkdir()
    return directory


@pytest.mark.parametrize(
    ("mode", "attributes"),
    [
        (stat.S_IFLNK, 0),
        (stat.S_IFREG, REPARSE_POINT),
        (stat.S_IFDIR, REPARSE_POINT),
    ],
)
def test_unsafe_report_entries_are_ignored(
    reports_dir, monkeypatch, mode, attributes
):
    """Reject simulated symbolic links and reparse points."""
    report = reports_dir / REPORT_FILENAME
    report.write_text("fictional,data\n", encoding="utf-8")

    original_lstat = Path.lstat

    def simulated_lstat(path):
        if path == report:
            return SimpleNamespace(
                st_mode=mode,
                st_file_attributes=attributes,
                st_size=100,
            )

        return original_lstat(path)

    monkeypatch.setattr(Path, "lstat", simulated_lstat)

    assert discover_reports(reports_dir) == []


@pytest.mark.parametrize(
    ("mode", "attributes"),
    [
        (stat.S_IFLNK, 0),
        (stat.S_IFDIR, REPARSE_POINT),
    ],
)
def test_unsafe_reports_directory_is_rejected(
    reports_dir, monkeypatch, mode, attributes
):
    """Reject a redirected reports directory."""
    original_lstat = Path.lstat

    def simulated_lstat(path):
        if path == reports_dir:
            return SimpleNamespace(
                st_mode=mode,
                st_file_attributes=attributes,
            )

        return original_lstat(path)

    monkeypatch.setattr(Path, "lstat", simulated_lstat)

    with pytest.raises(ValueError):
        discover_reports(reports_dir)


def test_report_disappearing_during_discovery(
    reports_dir, monkeypatch
):
    """Handle a report disappearing during enumeration."""
    report = reports_dir / REPORT_FILENAME
    report.write_text("fictional,data\n", encoding="utf-8")

    original_lstat = Path.lstat

    def simulated_lstat(path):
        if path == report:
            raise FileNotFoundError("Simulated missing report")

        return original_lstat(path)

    monkeypatch.setattr(Path, "lstat", simulated_lstat)

    assert discover_reports(reports_dir) == []


def test_inaccessible_reports_directory(
    reports_dir, monkeypatch
):
    """Do not silently hide directory permission errors."""
    original_lstat = Path.lstat

    def simulated_lstat(path):
        if path == reports_dir:
            raise PermissionError("Simulated access denied")

        return original_lstat(path)

    monkeypatch.setattr(Path, "lstat", simulated_lstat)

    with pytest.raises(PermissionError):
        discover_reports(reports_dir)


def test_discovery_does_not_open_report_contents(
    reports_dir, monkeypatch
):
    """Ensure inventory discovery uses metadata only."""
    report = reports_dir / REPORT_FILENAME
    report.write_text("fictional,data\n", encoding="utf-8")

    def forbidden_open(*args, **kwargs):
        pytest.fail("Inventory must not open report contents.")

    monkeypatch.setattr(Path, "open", forbidden_open)

    reports = discover_reports(reports_dir)

    assert len(reports) == 1
    assert reports[0].filename == REPORT_FILENAME
    assert reports[0].size_bytes > 0
