
"""Integration tests for the main console reporting dashboard."""

from unittest.mock import patch

from src import console


def test_main_menu_displays_reporting_dashboard_and_exit(capsys):
    """Verify the new dashboard and relocated Exit menu options."""
    console.display_menu()

    output = capsys.readouterr().out

    assert "16. Reporting Dashboard" in output
    assert "17. Exit" in output
    assert "16. Exit" not in output


def test_option_16_opens_reporting_dashboard():
    """Verify option 16 dispatches to the reporting dashboard."""
    with (
        patch.object(console, "display_header"),
        patch.object(console, "display_menu"),
        patch.object(console, "run_reporting_dashboard") as dashboard,
        patch("builtins.input", side_effect=["16", "17"]),
    ):
        console.run_console()

    dashboard.assert_called_once_with()


def test_reporting_dashboard_returns_without_extra_pause():
    """Verify the dashboard returns directly to the main menu."""
    with (
        patch.object(console, "display_header"),
        patch.object(console, "display_menu") as menu,
        patch.object(console, "run_reporting_dashboard") as dashboard,
        patch("builtins.input", side_effect=["16", "17"]) as prompt,
    ):
        console.run_console()

    dashboard.assert_called_once_with()
    assert menu.call_count == 2
    assert prompt.call_count == 2


def test_reporting_dashboard_can_be_opened_multiple_times():
    """Verify repeated dashboard access is supported."""
    with (
        patch.object(console, "display_header"),
        patch.object(console, "display_menu"),
        patch.object(console, "run_reporting_dashboard") as dashboard,
        patch("builtins.input", side_effect=["16", "16", "17"]) as prompt,
    ):
        console.run_console()

    assert dashboard.call_count == 2
    assert prompt.call_count == 3


def test_option_17_exits_without_opening_dashboard(capsys):
    """Verify Exit does not invoke the reporting dashboard."""
    with (
        patch.object(console, "display_header"),
        patch.object(console, "display_menu"),
        patch.object(console, "run_reporting_dashboard") as dashboard,
        patch("builtins.input", return_value="17") as prompt,
    ):
        console.run_console()

    dashboard.assert_not_called()
    prompt.assert_called_once()

    assert "Exiting Shore IT Onboarding." in capsys.readouterr().out


def test_invalid_selection_displays_updated_menu_range(capsys):
    """Verify invalid selections display the updated option range."""
    with (
        patch.object(console, "display_header"),
        patch.object(console, "display_menu"),
        patch.object(console, "run_reporting_dashboard") as dashboard,
        patch("builtins.input", side_effect=["18", "17"]) as prompt,
    ):
        console.run_console()

    dashboard.assert_not_called()
    assert prompt.call_count == 2

    output = capsys.readouterr().out

    assert "Invalid selection. Please choose 1 through 17." in output


def test_reporting_dashboard_dispatch_does_not_write_audit_events():
    """Verify main-menu dashboard dispatch does not write audit events."""
    with (
        patch.object(console, "display_header"),
        patch.object(console, "display_menu"),
        patch.object(console, "run_reporting_dashboard") as dashboard,
        patch.object(console, "record_audit_event") as audit_writer,
        patch("builtins.input", side_effect=["16", "17"]),
    ):
        console.run_console()

    dashboard.assert_called_once_with()
    audit_writer.assert_not_called()
