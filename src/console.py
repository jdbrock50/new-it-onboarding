"""Console interface for the Shore IT Onboarding application."""

import csv
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

from google.auth.exceptions import GoogleAuthError
from googleapiclient.errors import HttpError
from httplib2 import HttpLib2Error

from src.audit import AuditWriteError, load_audit_events, record_audit_event
from src.audit_export import export_audit_events_csv, export_audit_summary_csv
from src.audit_filters import filter_audit_events
from src.audit_summary import summarize_audit_events
from src.checklist import create_checklist
from src.config import GOOGLE_DOMAIN
from src.console_reporting_dashboard import run_reporting_dashboard
from src.employee import Employee, employee_from_history, validate_new_employee
from src.google_workspace import (
    get_workspace_group_usernames,
    get_workspace_usernames,
)
from src.group_approval import (
    GroupApprovalError,
    complete_group_approval_review,
    record_group_decision,
    reopen_group_approval_review,
    restore_group_approval_review,
    start_group_approval_review,
)
from src.group_approval_reporting import (
    export_group_approval_report_csv,
    generate_group_approval_report,
)
from src.group_recommendations import recommend_groups
from src.input_validation import (
    clean_text,
    parse_additional_programs,
    parse_start_date,
    validate_email,
)
from src.history import (
    ACTIVE_STATUSES,
    VALID_STATUSES,
    StatusOutcomeAuditError,
    StatusPolicyError,
    StatusWriteError,
    get_existing_usernames,
    get_pending_onboardings,
    get_upcoming_hires,
    load_onboarding_history,
    save_onboarding_record,
    update_onboarding_status,
    validate_status_transition,
)
from src.onboarding import generate_onboarding_tasks
from src.overdue_alerts import build_overdue_alerts
from src.progress_dashboard import build_progress_dashboard
from src.task_progress import (
    apply_task_progress,
    calculate_task_progress,
    set_task_completed,
)
from src.username import resolve_username, validate_required_name

DEVICE_OPTIONS = {
    "1": "Chromebook",
    "2": "Windows",
    "3": "MacBook",
    "4": "iPhone",
    "5": "iPad",
    "6": "Android",
    "7": "None",
}

STATUS_OPTIONS = {
    "1": "Pending",
    "2": "In Progress",
    "3": "Completed",
    "4": "Cancelled",
}


def display_header() -> None:
    """Display the application header."""
    print()
    print("=" * 60)
    print("SHORE EDUCATIONAL COLLABORATIVE")
    print("IT ONBOARDING")
    print("=" * 60)


def display_menu() -> None:
    """Display the main application menu."""
    print()
    print("1. Create New Onboarding")
    print("2. View Pending Onboardings")
    print("3. View Upcoming Hires")
    print("4. View Onboarding History")
    print("5. Update Onboarding Status")
    print("6. View Audit Log")
    print("7. View Audit Summary")
    print("8. Export Audit Events to CSV")
    print("9. Export Audit Summary to CSV")
    print("10. Manage Onboarding Checklist")
    print("11. View Onboarding Progress Dashboard")
    print("12. View Overdue Onboarding Alerts")
    print("13. Review Google Workspace Group Recommendations")
    print("14. View Group Approval Reporting Dashboard")
    print("15. Export Group Approval Report to CSV")
    print("16. Reporting Dashboard")
    print("17. Exit")
    print()


def get_required_input(
    prompt: str, validator: Callable[[str], str] = clean_text
) -> str:
    """Prompt until a nonempty, valid value is supplied."""
    while True:
        value = input(prompt)
        if not value.strip():
            print("This field is required. Please try again.")
            continue
        try:
            return validator(value)
        except ValueError as exc:
            print(f"Invalid input: {exc} Please try again.")


def get_optional_input(prompt: str) -> str:
    """Accept an empty optional field or a validated single-line value."""
    while True:
        value = input(prompt)
        if not value.strip():
            return ""
        try:
            return clean_text(value)
        except ValueError as exc:
            print(f"Invalid input: {exc} Please try again.")


def get_additional_programs() -> list[str]:
    """Prompt until the optional program list satisfies the local policy."""
    while True:
        value = input("Additional programs (comma-separated, optional): ")
        try:
            return parse_additional_programs(value)
        except ValueError as exc:
            print(f"Invalid input: {exc} Please try again.")


def get_start_date() -> date:
    """Prompt for and validate an employee start date."""
    while True:
        value = input("Start date (YYYY-MM-DD): ")
        try:
            return parse_start_date(value)
        except ValueError:
            print("Invalid date. Please use YYYY-MM-DD.")


def get_device_needs() -> list[str]:
    """Display the device menu and return selected devices."""
    while True:
        print()
        print("Device Needs")
        print("-" * 30)
        print("1. Chromebook")
        print("2. Windows Laptop")
        print("3. MacBook")
        print("4. iPhone")
        print("5. iPad")
        print("6. Android")
        print("7. None")
        print()
        print("Enter multiple selections separated by commas.")
        print("Example: 2,6")

        selection = input("Selection: ").strip()
        if not selection:
            print("Please make a selection.")
            continue

        choices = [
            choice.strip()
            for choice in selection.split(",")
            if choice.strip()
        ]

        if not choices:
            print("Please make a selection.")
            continue

        if any(choice not in DEVICE_OPTIONS for choice in choices):
            print(
                "Invalid selection. "
                "Please choose options 1 through 7."
            )
            continue

        if "7" in choices and len(choices) > 1:
            print("'None' cannot be selected with another device.")
            continue

        if "7" in choices:
            return []

        devices = []
        for choice in choices:
            device = DEVICE_OPTIONS[choice]
            if device not in devices:
                devices.append(device)

        return devices


def collect_employee_information() -> Employee:
    """Collect new employee information."""
    print()
    print("CREATE NEW ONBOARDING")
    print("=" * 60)
    print()

    first_name = get_required_input(
        "First name: ", lambda value: validate_required_name(value, "First name")
    )
    middle_name = get_optional_input("Middle name (optional): ")
    last_name = get_required_input(
        "Last name: ", lambda value: validate_required_name(value, "Last name")
    )
    job_title = get_required_input("Position: ")
    department = get_required_input("Department: ")
    program = get_required_input("Primary program (enter None if not applicable): ")
    additional_programs = get_additional_programs()
    location = get_required_input("Location: ")
    supervisor = get_required_input("Supervisor: ")
    personal_email = get_required_input("Personal email: ", validate_email)
    start_date = get_start_date()
    device_needs = get_device_needs()

    return Employee(
        first_name=first_name,
        middle_name=middle_name,
        last_name=last_name,
        job_title=job_title,
        program=program,
        department=department,
        additional_programs=additional_programs,
        location=location,
        supervisor=supervisor,
        start_date=start_date,
        personal_email=personal_email,
        device_needs=device_needs,
    )


def _resolve_employee_email_with_details(
    employee: Employee,
) -> tuple[str, str, bool, dict[str, str]]:
    """Resolve an email and return each directory lookup's result."""
    existing_usernames = get_existing_usernames()

    print()
    print("Checking Shore Google Workspace directory...")

    verification_complete = True
    lookup_results: dict[str, str] = {}
    for label, lookup in (
        ("Users", get_workspace_usernames),
        ("Groups", get_workspace_group_usernames),
    ):
        try:
            reserved = lookup()
        except (HttpError, GoogleAuthError, HttpLib2Error, OSError, ValueError) as exc:
            verification_complete = False
            lookup_results[label.lower()] = "failed"
            print(f"WARNING: Google Workspace {label} lookup failed.")
            print(f"Error type: {type(exc).__name__}")
        else:
            lookup_results[label.lower()] = "success"
            existing_usernames.update(reserved)
            print(f"{label} directory addresses checked: {len(reserved)}")

    if verification_complete:
        print("Google Workspace directory check successful.")
        print(f"Directory addresses checked: {len(existing_usernames)}")
    else:
        print("WARNING: Google Workspace verification failed.")
        print("Only successful lookups and local reservations were checked.")
        print("Username availability is NOT verified.")

    username = resolve_username(
        first_name=employee.first_name,
        middle_name=employee.middle_name,
        last_name=employee.last_name,
        existing_usernames=existing_usernames,
    )

    return (
        username,
        f"{username}@{GOOGLE_DOMAIN}",
        verification_complete,
        lookup_results,
    )


def _resolve_employee_email_with_verification(
    employee: Employee,
) -> tuple[str, str, bool]:
    """Preserve the existing three-value verification interface."""
    username, email, verified, _results = _resolve_employee_email_with_details(
        employee
    )
    return username, email, verified


def resolve_employee_email(employee: Employee) -> tuple[str, str]:
    """Return a proposed username and email, preserving the public API."""
    username, email, _verified = _resolve_employee_email_with_verification(employee)
    return username, email


def confirm_unverified_email(shore_email: str) -> bool:
    """Require explicit approval when directory verification is incomplete."""
    print()
    print("WARNING: GOOGLE WORKSPACE VERIFICATION INCOMPLETE")
    print("-" * 60)
    print("The proposed Shore email was NOT fully verified.")
    print(f"Proposed Email: {shore_email}")
    print("Creating this onboarding could result in a duplicate address.")
    confirmation = input(
        "Proceed with an UNVERIFIED email? (Y/N): "
    ).strip().lower()
    return confirmation in {"y", "yes"}


def _record_required_audit_event(
    event_type: str,
    *,
    shore_email: str,
    details: dict[str, object],
) -> bool:
    """Record an event, stopping the current workflow on audit failure."""
    try:
        record_audit_event(
            event_type,
            employee_email=shore_email,
            details=details,
        )
    except AuditWriteError:
        print()
        print(f"ERROR: {event_type} audit could not be saved.")
        print("Onboarding stopped because audit logging is unavailable.")
        return False
    return True


def display_group_recommendations(employee: Employee) -> None:
    """Display read-only group recommendations before onboarding approval."""
    print()
    print("GOOGLE WORKSPACE GROUP RECOMMENDATIONS (READ-ONLY)")
    print("-" * 60)
    try:
        result = recommend_groups(employee)
    except (ValueError, TypeError, KeyError) as exc:
        print(f"Unable to calculate group recommendations ({type(exc).__name__}).")
        print("Review group membership manually before granting access.")
        return

    if not result.recommendations:
        print("No groups recommended. Review membership manually.")

    for group in result.recommendations:
        policy = group.policy.value.replace("_", " ").upper()
        label = "INHERITED" if group.inherited else policy
        print(f"- {group.name} <{group.email}>")
        print(f"  Policy: {label}")
        print(f"  Reason: {group.reason}")
        if group.parent_emails:
            print(f"  Parent groups: {', '.join(group.parent_emails)}")

    if result.review_notes:
        print()
        print("MANUAL REVIEW NOTES")
        for note in result.review_notes:
            print(f"- {note}")

    print()
    print("Recommendations are advisory only. No group membership is changed.")
    print("IT must verify and approve access before assigning groups.")


def create_new_onboarding() -> None:
    """Create a new employee onboarding with required audit checkpoints."""
    employee = collect_employee_information()
    try:
        validate_new_employee(employee)
    except ValueError:
        print("Invalid employee information. No onboarding was created.")
        return
    try:
        username, shore_email, verified, lookup_results = (
            _resolve_employee_email_with_details(employee)
        )
    except (OSError, ValueError, TypeError) as exc:
        print(f"Unable to resolve employee identity ({type(exc).__name__}).")
        print("Review local history before retrying. No onboarding was created.")
        return

    if not _record_required_audit_event(
        "verification_completed",
        shore_email=shore_email,
        details={
            "users_lookup": lookup_results["users"],
            "groups_lookup": lookup_results["groups"],
            "verification_complete": verified,
            "original_username": employee.proposed_username,
            "resolved_username": username,
            "username_collision": username != employee.proposed_username,
        },
    ):
        print("No checklist or history was created.")
        return

    base_username = employee.proposed_username
    collision_detected = username != base_username

    print()
    print("ONBOARDING SUMMARY")
    print("-" * 60)
    print(f"Employee: {employee.full_name}")
    print(f"Position: {employee.job_title}")
    print(f"Department: {employee.department}")
    print(f"Primary Program: {employee.program}")
    print(f"Additional Programs: {', '.join(employee.additional_programs) or 'None'}")
    print(f"Location: {employee.location}")
    print(f"Supervisor: {employee.supervisor}")
    print(f"Start Date: {employee.start_date}")
    print(f"Personal Email: {employee.personal_email}")

    if collision_detected:
        print(f"Original Username: {base_username}")
        print("Username Collision: Yes")

    print(f"Resolved Username: {username}")
    print(f"Shore Email: {shore_email}")

    if employee.device_needs:
        print(f"Devices: {', '.join(employee.device_needs)}")
    else:
        print("Devices: None")

    display_group_recommendations(employee)

    administrator_name = None
    approval_reason = None
    if not verified:
        if not confirm_unverified_email(shore_email):
            if not _record_required_audit_event(
                "override_declined",
                shore_email=shore_email,
                details={"verification_complete": False},
            ):
                return
            if not _record_required_audit_event(
                "onboarding_cancelled",
                shore_email=shore_email,
                details={
                    "stage": "unverified_email_override",
                    "verification_complete": False,
                },
            ):
                return
            print()
            print("Onboarding cancelled. No records were created.")
            return

        administrator_name = get_required_input("Approving administrator name: ")
        approval_reason = get_required_input("Override approval reason: ")
        if not _record_required_audit_event(
            "override_approved",
            shore_email=shore_email,
            details={
                "administrator_name": administrator_name,
                "approval_reason": approval_reason,
                "verification_complete": False,
            },
        ):
            return

    print()
    confirmation = input("Create this onboarding? (Y/N): ").strip().lower()
    if confirmation not in {"y", "yes"}:
        if not _record_required_audit_event(
            "onboarding_cancelled",
            shore_email=shore_email,
            details={
                "stage": "final_confirmation",
                "verification_complete": verified,
                "override_approved": not verified,
            },
        ):
            return
        print()
        print("Onboarding cancelled.")
        return

    # Correlate creation authorization and outcome with the permanent ID.
    onboarding_id = str(uuid4())
    creation_details = {
        "onboarding_id": onboarding_id,
        "verification_complete": verified,
        "override_approved": not verified,
        "administrator_name": administrator_name,
    }
    if not _record_required_audit_event(
        "onboarding_creation_authorized",
        shore_email=shore_email,
        details=creation_details,
    ):
        return

    stage = "checklist"
    try:
        tasks = generate_onboarding_tasks(employee, shore_email=shore_email)
        checklist_path = create_checklist(
            employee,
            tasks,
            shore_email=shore_email,
            onboarding_id=onboarding_id,
            replace_existing=False,
        )
        stage = "history"
        history_path = save_onboarding_record(
            employee,
            shore_email=shore_email,
            onboarding_id=onboarding_id,
        )
    except (OSError, ValueError, TypeError, csv.Error) as exc:
        _record_required_audit_event(
            "onboarding_creation_failed",
            shore_email=shore_email,
            details={
                **creation_details, "stage": stage,
                "error_type": type(exc).__name__,
            },
        )
        print(f"Unable to complete onboarding creation ({type(exc).__name__}).")
        print("WARNING: Checklist/history may already exist; review them manually.")
        print(f"Onboarding ID: {onboarding_id}")
        return

    # This event follows the side effects: it must never claim success early.
    if not _record_required_audit_event(
        "onboarding_created",
        shore_email=shore_email,
        details={
            **creation_details,
            "checklist_path": str(checklist_path),
            "history_path": str(history_path),
        },
    ):
        print("WARNING: Checklist/history may already exist; review them manually.")
        print(f"Onboarding ID: {onboarding_id}")
        return

    print()
    print("Onboarding created successfully.")
    print(f"Shore Email: {shore_email}")
    print(f"Checklist: {checklist_path}")
    print(f"History: {history_path}")


def get_record_full_name(record: dict[str, str]) -> str:
    """Return the full name stored in a history record."""
    name_parts = [
        record.get("first_name", "").strip(),
        record.get("middle_name", "").strip(),
        record.get("last_name", "").strip(),
    ]
    return " ".join(part for part in name_parts if part)


def display_records(records: list[dict[str, str]]) -> None:
    """Display onboarding records in a readable format."""
    if not records:
        print()
        print("No onboarding records found.")
        return

    print()
    for number, record in enumerate(records, start=1):
        full_name = get_record_full_name(record)
        print(f"{number}. {full_name}")
        print(f"   Position: {record.get('position', '')}")
        print(f"   Department: {record.get('department', '') or 'Not specified'}")
        print(f"   Program: {record.get('program', '')}")
        print(f"   Location: {record.get('location', '')}")
        print(f"   Start Date: {record.get('start_date', '')}")
        print(f"   Shore Email: {record.get('shore_email', '')}")
        print(f"   Devices: {record.get('devices', '') or 'None'}")
        print(f"   Status: {record.get('status', '')}")
        print()


def view_pending_onboardings() -> None:
    """Display unfinished onboarding records."""
    print()
    print("PENDING ONBOARDINGS")
    print("=" * 60)
    display_records(get_pending_onboardings())


def view_upcoming_hires() -> None:
    """Display upcoming employee start dates."""
    print()
    print("UPCOMING HIRES")
    print("=" * 60)
    display_records(get_upcoming_hires())


def view_onboarding_history() -> None:
    """Display all onboarding history."""
    print()
    print("ONBOARDING HISTORY")
    print("=" * 60)
    display_records(load_onboarding_history())


def view_audit_log() -> None:
    """Display recent audit events with optional email, type, and date filters."""
    print()
    print("AUDIT LOG — 20 MOST RECENT EVENTS")
    print("=" * 60)

    try:
        events = load_audit_events()
    except (OSError, ValueError, TypeError) as exc:
        print(f"Unable to read audit log ({type(exc).__name__}).")
        return

    if not events:
        print("No audit events found.")
        return

    print()
    print("Search audit events (leave all fields blank to show all).")
    email_query = input("Employee email contains (optional): ").strip()
    type_query = input("Event type (optional): ").strip()
    start_query = input("Start date (YYYY-MM-DD, optional): ").strip()
    end_query = input("End date (YYYY-MM-DD, optional): ").strip()
    try:
        matching_events = filter_audit_events(
            events,
            employee_email=email_query,
            event_type=type_query,
            start_date=start_query,
            end_date=end_query,
        )
    except ValueError as exc:
        print(f"Invalid audit search: {exc}")
        return

    if not matching_events:
        print("No matching audit events found.")
        return

    print(f"Matching events: {len(matching_events)}")
    print("Showing up to 20 most recent matching events.")
    for number, event in enumerate(reversed(matching_events[-20:]), start=1):
        print(f"{number}. {event.get('timestamp', 'Unknown timestamp')}")
        print(f"   Event: {event.get('event_type', 'Unknown event')}")
        print(f"   Employee: {event.get('employee_email', 'Unknown email')}")
        print()



def view_audit_summary() -> None:
    """Display read-only summary counts from recorded onboarding audit events."""
    print()
    print("AUDIT SUMMARY REPORT")
    print("=" * 60)

    try:
        events = load_audit_events()
    except (OSError, ValueError, TypeError) as exc:
        print(f"Unable to read audit log ({type(exc).__name__}).")
        return

    if not events:
        print("No audit events found.")
        return

    summary = summarize_audit_events(events)
    print(f"Total audit events: {summary['total_events']}")
    print(f"Unique employee emails: {summary['unique_employee_emails']}")
    print()
    print("EVENT COUNTS BY TYPE")
    print("-" * 60)
    for event_type, count in summary["events_by_type"].items():
        print(f"{event_type}: {count}")

    outcomes = summary["verification_outcomes"]
    print()
    print("GOOGLE WORKSPACE VERIFICATION OUTCOMES")
    print("-" * 60)
    print(f"Successful: {outcomes['successful']}")
    print(f"Incomplete: {outcomes['incomplete']}")
    print(f"Unknown: {outcomes['unknown']}")

    print()
    print("ADMINISTRATOR OVERRIDES")
    print("-" * 60)
    print(f"Approved: {summary['overrides_approved']}")
    print(f"Declined: {summary['overrides_declined']}")

    print()
    print("ONBOARDING OUTCOMES")
    print("-" * 60)
    print(f"Created: {summary['onboardings_created']}")
    print(f"Cancelled: {summary['onboardings_cancelled']}")



def _audit_report_path(report_type: str) -> Path:
    """Choose a timestamped report path without replacing an existing file."""
    folder = Path("reports")
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")
    return folder / f"audit_{report_type}_{stamp}.csv"


def export_audit_events_report() -> None:
    """Export audit events, optionally filtered by email, type, and dates."""
    print()
    print("EXPORT AUDIT EVENTS TO CSV")
    print("=" * 60)
    try:
        events = load_audit_events()
    except (OSError, ValueError, TypeError) as exc:
        print(f"Unable to read audit log ({type(exc).__name__}).")
        return
    if not events:
        print("No audit events found. No CSV was created.")
        return

    print("Filter events (leave all fields blank to export all events).")
    email_query = input("Employee email contains (optional): ").strip()
    type_query = input("Event type (optional): ").strip()
    start_query = input("Start date (YYYY-MM-DD, optional): ").strip()
    end_query = input("End date (YYYY-MM-DD, optional): ").strip()
    try:
        matching = filter_audit_events(
            events,
            employee_email=email_query,
            event_type=type_query,
            start_date=start_query,
            end_date=end_query,
        )
    except ValueError as exc:
        print(f"Invalid audit search: {exc}")
        return
    if not matching:
        print("No matching audit events found. No CSV was created.")
        return
    try:
        path = export_audit_events_csv(matching, _audit_report_path("events"))
    except (OSError, ValueError, TypeError) as exc:
        print(f"Unable to export audit events ({type(exc).__name__}).")
        return
    print(f"Exported {len(matching)} audit events to: {path}")


def export_audit_summary_report() -> None:
    """Export aggregated audit statistics to CSV without changing the log."""
    print()
    print("EXPORT AUDIT SUMMARY TO CSV")
    print("=" * 60)
    try:
        events = load_audit_events()
    except (OSError, ValueError, TypeError) as exc:
        print(f"Unable to read audit log ({type(exc).__name__}).")
        return
    if not events:
        print("No audit events found. No CSV was created.")
        return
    try:
        summary = summarize_audit_events(events)
        path = export_audit_summary_csv(summary, _audit_report_path("summary"))
    except (OSError, ValueError, TypeError) as exc:
        print(f"Unable to export audit summary ({type(exc).__name__}).")
        return
    print(f"Exported summary of {len(events)} audit events to: {path}")


def select_history_record(
    records: list[dict[str, str]],
) -> int | None:
    """Prompt the user to select an onboarding record."""
    while True:
        selection = input(
            "Select employee number or C to cancel: "
        ).strip()

        if selection.lower() == "c":
            return None

        try:
            record_number = int(selection)
        except ValueError:
            print("Please enter a valid employee number.")
            continue

        if record_number < 1 or record_number > len(records):
            print("Employee number is out of range.")
            continue

        return record_number


def select_new_status() -> str | None:
    """Prompt the user to select a new status."""
    print()
    print("1. Pending")
    print("2. In Progress")
    print("3. Completed")
    print("4. Cancelled")
    print("5. Cancel")
    print()

    while True:
        selection = input("Select new status: ").strip()

        if selection == "5":
            return None

        status = STATUS_OPTIONS.get(selection)
        if status in VALID_STATUSES:
            return status

        print("Please choose an option from 1 through 5.")


def update_status() -> None:
    """Request an attributed, audited change to a selected onboarding record."""
    print()
    print("UPDATE ONBOARDING STATUS")
    print("=" * 60)

    try:
        records = load_onboarding_history()
    except (OSError, ValueError, csv.Error) as exc:
        print(f"Unable to read onboarding history ({type(exc).__name__}).")
        return
    if not records:
        print()
        print("No onboarding records found.")
        return

    display_records(records)
    record_number = select_history_record(records)
    if record_number is None:
        print()
        print("Status update cancelled.")
        return

    selected_record = records[record_number - 1]
    full_name = get_record_full_name(selected_record)
    print()
    print("-" * 60)
    print(f"Employee: {full_name}")
    print(f"Current Status: {selected_record.get('status', '')}")

    new_status = select_new_status()
    if new_status is None:
        print()
        print("Status update cancelled.")
        return

    try:
        validate_status_transition(selected_record.get("status", ""), new_status)
    except ValueError as exc:
        print(f"{exc} No status change was made.")
        return

    print()
    confirmation = input(
        f"Change status to '{new_status}'? (Y/N): "
    ).strip().lower()
    if confirmation not in {"y", "yes"}:
        print()
        print("Status update cancelled.")
        return

    administrator_name = get_required_input("Administrator name: ")
    change_reason = get_required_input("Status change reason: ")
    try:
        updated_record = update_onboarding_status(
            selected_record,
            new_status,
            administrator_name=administrator_name,
            change_reason=change_reason,
        )
    except StatusOutcomeAuditError:
        print("WARNING: Status was saved, but the outcome audit could not be recorded.")
        print("Review history and audit records before retrying.")
        return
    except AuditWriteError:
        print("Status change authorization could not be audited. No status change was made.")
        return
    except StatusWriteError:
        print("Unable to save status change. Review history and audit records before retrying.")
        return
    except (ValueError, OSError, TypeError, csv.Error) as exc:
        print(f"Status update rejected ({type(exc).__name__}). No status change was made.")
        # Policy and consistency violations have operator-readable, non-sensitive
        # messages; IO and malformed data errors should not expose raw paths/data.
        if isinstance(exc, StatusPolicyError):
            print(str(exc))
        return

    print()
    print("Onboarding status updated successfully.")
    print(f"Employee: {get_record_full_name(updated_record)}")
    print(f"Status: {updated_record['status']}")
    print(f"Updated: {updated_record['updated_at']}")


def manage_onboarding_checklist() -> None:
    """Manage saved task states without changing overall onboarding status."""
    print()
    print("MANAGE ONBOARDING CHECKLIST")
    print("=" * 60)
    try:
        records = load_onboarding_history()
    except (OSError, ValueError) as exc:
        print(f"Unable to read onboarding history ({type(exc).__name__}).")
        return
    if not records:
        print("No onboarding records found.")
        return

    display_records(records)
    number = select_history_record(records)
    if number is None:
        print("Checklist management cancelled.")
        return

    record = records[number - 1]
    onboarding_id = record.get("onboarding_id", "").strip()
    if not onboarding_id:
        print("This record has no onboarding ID. No changes were made.")
        return
    if sum(
        (candidate.get("onboarding_id") or "").strip() == onboarding_id
        for candidate in records
    ) != 1:
        print("This onboarding ID is ambiguous. No changes were made.")
        return
    if record.get("status") not in ACTIVE_STATUSES:
        print("Checklist changes require a Pending or In Progress onboarding.")
        print("Reopen or reactivate the record through the status menu first.")
        return
    try:
        employee = employee_from_history(record)
        tasks = generate_onboarding_tasks(
            employee, shore_email=record.get("shore_email", "")
        )
        apply_task_progress(onboarding_id, tasks)
    except (KeyError, ValueError, TypeError, OSError) as exc:
        print(f"Unable to load checklist ({type(exc).__name__}).")
        return

    while True:
        progress = calculate_task_progress(tasks)
        print()
        print(f"Employee: {get_record_full_name(record)}")
        print(f"Progress: {progress['completed']}/{progress['total']} "
              f"({progress['percentage']}%)")
        print("Overall onboarding status: " + record.get("status", ""))
        print("-" * 60)
        for index, task in enumerate(tasks, start=1):
            mark = "X" if task.completed else " "
            print(f"{index}. [{mark}] {task.category}: {task.description}")
        print()
        choice = input("Task number to toggle, or C to return: ").strip()
        if choice.lower() == "c":
            return
        try:
            index = int(choice)
        except ValueError:
            print("Please enter a valid task number.")
            continue
        if index < 1 or index > len(tasks):
            print("Task number is out of range.")
            continue

        task = tasks[index - 1]
        new_state = not task.completed
        label = "complete" if new_state else "pending"
        confirmation = input(
            f"Mark '{task.description}' as {label}? (Y/N): "
        ).strip().lower()
        if confirmation not in {"y", "yes"}:
            print("No changes made.")
            continue

        # Correlate authorization and outcome without treating intent as success.
        audit_details = {
            "change_id": str(uuid4()),
            "onboarding_id": onboarding_id,
            "task_category": task.category,
            "task_description": task.description,
            "previous_completed": task.completed,
            "requested_completed": new_state,
        }
        if not _record_required_audit_event(
            "task_progress_change_authorized",
            shore_email=record.get("shore_email", ""),
            details=audit_details,
        ):
            return
        try:
            set_task_completed(onboarding_id, task, new_state)
        except (OSError, ValueError, TypeError) as exc:
            _record_required_audit_event(
                "task_progress_change_failed",
                shore_email=record.get("shore_email", ""),
                details={**audit_details, "error_type": type(exc).__name__},
            )
            print(f"Unable to save task progress ({type(exc).__name__}).")
            print("The authorization was audited. Verify stored progress before retrying.")
            return
        task.completed = new_state
        if not _record_required_audit_event(
            "task_progress_changed",
            shore_email=record.get("shore_email", ""),
            details=audit_details,
        ):
            print("WARNING: Progress was saved, but the outcome audit could not be recorded.")
            print("The text checklist was not regenerated. Review local records before retrying.")
            return
        print(f"Task marked {label}.")
        try:
            path = create_checklist(
                employee,
                tasks,
                shore_email=record.get("shore_email", ""),
                onboarding_id=onboarding_id,
            )
        except (OSError, ValueError) as exc:
            print(f"WARNING: Text checklist could not be updated ({type(exc).__name__}).")
            print("Progress was saved. Reopen this menu to retry later.")
        else:
            print(f"Updated checklist: {path}")


def view_onboarding_progress_dashboard() -> None:
    """Display read-only task completion and onboarding status totals."""
    print()
    print("ONBOARDING PROGRESS DASHBOARD")
    print("=" * 60)
    try:
        records = load_onboarding_history()
        report = build_progress_dashboard(records)
    except (OSError, ValueError, TypeError) as exc:
        print(f"Unable to build progress dashboard ({type(exc).__name__}).")
        return

    if not report["rows"]:
        print("No onboarding records found.")
        return

    for number, row in enumerate(report["rows"], start=1):
        print()
        print(f"{number}. {row['employee']}")
        print(f"   Shore Email: {row['shore_email'] or 'Not assigned'}")
        print(f"   Overall Status: {row['status']}")
        if row["error"]:
            print(f"   Progress unavailable: {row['error']}")
        else:
            print(
                f"   Checklist Progress: {row['completed']}/{row['total']} "
                f"({row['percentage']}%)"
            )

    print()
    print("DASHBOARD SUMMARY")
    print("-" * 60)
    print(f"Total onboardings: {report['total_onboardings']}")
    print(f"Completed checklists: {report['completed_checklists']}")
    print(f"Incomplete checklists: {report['incomplete_checklists']}")
    print(f"Records with errors: {report['errors']}")
    print("Overall onboarding statuses:")
    for status, count in sorted(report["status_counts"].items()):
        print(f"   {status}: {count}")



def view_overdue_onboarding_alerts() -> None:
    """Display read-only alerts for incomplete onboarding checklists."""
    print()
    print("OVERDUE ONBOARDING ALERTS")
    print("=" * 60)
    print("Filter alerts (leave blank to show all).")
    program = input("Filter by program (Enter for all): ").strip()
    location = input("Filter by location (Enter for all): ").strip()
    priority = input("Filter by priority (All/Critical/High/Medium/Low; Enter for all): ").strip()
    try:
        records = load_onboarding_history()
        report = build_overdue_alerts(
            records,
            program=program or None,
            location=location or None,
            priority=priority or None,
        )
    except (OSError, ValueError, TypeError) as exc:
        print(f"Unable to build overdue alerts ({type(exc).__name__}).")
        return

    print(f"As of: {report['as_of']}")
    print(f"Upcoming window: {report['upcoming_days']} days")
    print(f"Program filter: {program or 'All'}")
    print(f"Location filter: {location or 'All'}")
    print(f"Priority filter: {priority or 'All'}")
    print()
    print("ALERT SUMMARY")
    print("-" * 60)
    for category in ("Overdue", "Due Today", "Upcoming"):
        print(f"{category}: {report['counts'][category]}")
    print(f"Total alerts: {report['total_alerts']}")
    print(f"Records with errors: {len(report['errors'])}")

    print()
    print("PRIORITY SUMMARY")
    print("-" * 60)
    for level in ("Critical", "High", "Medium", "Low"):
        print(f"{level}: {report['priority_counts'][level]}")

    if not records:
        print("No onboarding records found.")
    elif not report["alerts"]:
        print("No active onboarding alerts found.")
    else:
        print()
        print("ACTIVE ALERTS")
        print("-" * 60)
        for number, alert in enumerate(report["alerts"], start=1):
            print(f"{number}. {alert['employee']} — {alert['alert']}")
            print(f"   Priority: {alert['priority']}")
            print(f"   Start Date: {alert['start_date']}")
            print(f"   Shore Email: {alert['shore_email'] or 'Not assigned'}")
            print(f"   Overall Status: {alert['status']}")
            print(f"   Program: {alert.get('program') or 'Not specified'}")
            print(f"   Location: {alert.get('location') or 'Not specified'}")
            if alert["alert"] == "Overdue":
                print(f"   Days Overdue: {alert['days_overdue']}")
            elif alert["alert"] == "Upcoming":
                print(f"   Days Until Start: {alert['days_until_start']}")
            print(f"   Tasks Remaining: {alert['remaining']}")
            print(
                f"   Checklist Progress: {alert['completed']}/{alert['total']} "
                f"({alert['percentage']}%)"
            )

    if report["errors"]:
        print()
        print("RECORDS REQUIRING REVIEW")
        print("-" * 60)
        for error in report["errors"]:
            print(f"{error['employee']}: {error['error']}")


def select_group_for_review(review) -> str | None:
    """Select a group from a restored local review without changing decisions.

    Returns the selected group's email, or None when cancelled or empty.
    """
    groups = list(review.groups.values())
    if not groups:
        print("No groups are available for decision review.")
        return None

    print()
    print("SELECT GROUP FOR LOCAL DECISION REVIEW")
    print("-" * 60)
    for number, group in enumerate(groups, start=1):
        decision = group.decision.value.replace("_", " ").title()
        print(f"{number}. {group.group_name} <{group.group_email}> — {decision}")

    while True:
        try:
            selection = input("Select group number or C to cancel: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("Group selection cancelled. No decisions were recorded.")
            return None

        if selection.casefold() == "c":
            print("Group selection cancelled. No decisions were recorded.")
            return None
        try:
            number = int(selection)
        except ValueError:
            print("Please enter a valid group number or C to cancel.")
            continue
        if not 1 <= number <= len(groups):
            print("Group number is out of range.")
            continue
        return groups[number - 1].group_email


def select_group_decision() -> str | None:
    """Choose a local group decision without recording or applying it."""
    options = {
        "1": "approved",
        "2": "rejected",
        "3": "deferred",
    }
    print()
    print("SELECT LOCAL GROUP DECISION")
    print("-" * 60)
    print("1. Approve")
    print("2. Reject")
    print("3. Defer")
    print("4. Cancel")
    while True:
        try:
            choice = input("Select decision (1-4): ").strip()
        except (EOFError, KeyboardInterrupt, OSError):
            print("Decision selection cancelled. No decision was recorded.")
            return None
        if choice == "4" or choice.casefold() == "c":
            print("Decision selection cancelled. No decision was recorded.")
            return None
        decision = options.get(choice)
        if decision is not None:
            return decision
        print("Please choose 1, 2, 3, or 4 to cancel.")


def review_group_recommendations() -> None:
    """Check onboarding history before entering the local group review workflow."""
    print()
    print("GOOGLE WORKSPACE GROUP RECOMMENDATION REVIEW")
    print("=" * 60)
    try:
        records = load_onboarding_history()
    except (OSError, ValueError, TypeError) as exc:
        print(f"Unable to read onboarding history ({type(exc).__name__}).")
        return

    if not records:
        print("No onboarding records found.")
        return

    display_records(records)
    record_number = select_history_record(records)
    if record_number is None:
        print("Group recommendation review cancelled.")
        return

    selected_record = records[record_number - 1]
    print()
    print(f"Selected employee: {get_record_full_name(selected_record)}")
    try:
        employee = employee_from_history(selected_record)
    except (KeyError, ValueError, TypeError) as exc:
        print(f"Unable to load employee information ({type(exc).__name__}).")
        print("No approvals were recorded and no group memberships were changed.")
        return

    display_group_recommendations(employee)

    onboarding_id = selected_record.get("onboarding_id", "").strip()
    if not onboarding_id:
        print("This record has no onboarding ID. Existing review lookup skipped.")
        print("No approvals were recorded and no group memberships were changed.")
        return

    if sum(
        (record.get("onboarding_id") or "").strip() == onboarding_id
        for record in records
    ) != 1:
        print("This onboarding ID is ambiguous. Verify history before reviewing groups.")
        print("No approvals were recorded and no group memberships were changed.")
        return

    try:
        existing_review = restore_group_approval_review(onboarding_id=onboarding_id)
    except GroupApprovalError as exc:
        # Only the service's explicit "not found" outcome permits creation.
        if str(exc) == (
            "No group approval review exists for onboarding ID: "
            f"{onboarding_id}"
        ):
            existing_review = None
        else:
            print(f"Unable to restore group approval review ({type(exc).__name__}).")
            print("No approvals were recorded and no group memberships were changed.")
            return
    except (OSError, ValueError, TypeError) as exc:
        print(f"Unable to restore group approval review ({type(exc).__name__}).")
        print("No approvals were recorded and no group memberships were changed.")
        return

    if existing_review is None:
        print("No existing group approval review found for this onboarding.")
        print("Start a new local group approval review (confirmation required).")
        try:
            confirmation = input("Confirm starting a new local group approval review? [y/N]: ").strip().lower()
        except (EOFError, OSError):
            confirmation = ""
        if confirmation != "y":
            print("New local group approval review cancelled. No review was created.")
        else:
            try:
                administrator_name = input("Administrator name (required): ").strip()
            except (EOFError, OSError):
                administrator_name = ""
            if not administrator_name:
                print("Administrator name is required. No review was created.")
                return

            employee_email = selected_record.get("shore_email", "").strip()
            if not employee_email:
                print("Shore email is required. No review was created.")
                return

            try:
                recommendations = recommend_groups(employee)
                review = start_group_approval_review(
                    onboarding_id=onboarding_id,
                    employee_email=employee_email,
                    recommendations=recommendations,
                    administrator_name=administrator_name,
                )
            except (GroupApprovalError, AuditWriteError, OSError, ValueError, TypeError, KeyError) as exc:
                print(f"Unable to start group approval review ({type(exc).__name__}).")
                print("No group memberships were changed. Check the audit log before retrying.")
                return

            print("Local group approval review created successfully.")
            print(f"Review Status: {review.status.value.replace('_', ' ').title()}")
            print(f"Groups Awaiting Decisions: {len(review.unresolved_groups)}")
            print("No group memberships were changed.")
            return
    else:
        # A restored review must belong to the selected onboarding record.
        review_onboarding_id = getattr(existing_review, "onboarding_id", None)
        if (
            not isinstance(review_onboarding_id, str)
            or review_onboarding_id.strip() != onboarding_id
        ):
            print("Onboarding ID mismatch: existing review does not match the selected record.")
            print("Group decisions are hidden. Verify onboarding and audit records.")
            print("No approvals were recorded and no group memberships were changed.")
            return

        # Never disclose decisions from a review linked to another employee.
        review_email = getattr(existing_review, "employee_email", None)
        selected_email = selected_record.get("shore_email", "")
        if (
            not isinstance(review_email, str)
            or not isinstance(selected_email, str)
            or not review_email.strip()
            or not selected_email.strip()
            or review_email.strip().casefold() != selected_email.strip().casefold()
        ):
            print("Employee identity mismatch: existing review belongs to a different employee.")
            print("Group decisions are hidden. Verify onboarding and audit records.")
            print("No approvals were recorded and no group memberships were changed.")
            return

        print("Existing local group approval review found for this onboarding.")
        status = existing_review.status.value.replace("_", " ").title()
        print(f"Review Status: {status}")
        print("GROUP DECISIONS")
        print("-" * 60)
        for group in existing_review.groups.values():
            decision = group.decision.value.replace("_", " ").title()
            print(f"- {group.group_name} <{group.group_email}>")
            print(f"  Decision: {decision}")
        print(f"Outstanding Decisions: {len(existing_review.unresolved_groups)}")

        # Explicit opt-in: selection is local and does not record a decision.
        if existing_review.groups:
            try:
                choice = input("Select a group to review a decision? [y/N]: ").strip().casefold()
            except (EOFError, KeyboardInterrupt, OSError):
                choice = ""
            if choice in {"y", "yes"}:
                selected_group_email = select_group_for_review(existing_review)
                if selected_group_email is not None:
                    print(f"Selected group: {selected_group_email}")
                    selected_decision = select_group_decision()
                    if selected_decision is not None:
                        print("LOCAL GROUP DECISION PREVIEW (NOT SAVED)")
                        print(f"Group: {selected_group_email}")
                        print(f"Proposed Decision: {selected_decision.title()}")
                        print("No decision was saved during preview.")
                        if existing_review.status.value == "completed":
                            print("Completed reviews must be reopened before decisions can change.")
                        else:
                            try:
                                confirmation = input(
                                    "Save this LOCAL decision to the audit log? [y/N]: "
                                ).strip().casefold()
                            except (EOFError, KeyboardInterrupt, OSError):
                                confirmation = ""
                            if confirmation not in {"y", "yes"}:
                                print("Decision save cancelled. No decision was recorded.")
                            else:
                                try:
                                    administrator_name = input(
                                        "Administrator name (required): "
                                    ).strip()
                                except (EOFError, KeyboardInterrupt, OSError):
                                    administrator_name = ""
                                if not administrator_name:
                                    print("Administrator name is required. No decision was saved.")
                                else:
                                    group = existing_review.groups.get(selected_group_email)
                                    if group is None:
                                        print("Selected group is unavailable. No decision was saved.")
                                    else:
                                        previous_decision = group.decision.value
                                        change_reason = ""
                                        if previous_decision != "not_reviewed":
                                            try:
                                                change_reason = input(
                                                    "Reason for changing the existing decision (required): "
                                                ).strip()
                                            except (EOFError, KeyboardInterrupt, OSError):
                                                change_reason = ""
                                        if previous_decision != "not_reviewed" and not change_reason:
                                            print("A change reason is required. No decision was saved.")
                                        else:
                                            try:
                                                record_group_decision(
                                                    existing_review,
                                                    group_email=selected_group_email,
                                                    decision=selected_decision,
                                                    administrator_name=administrator_name,
                                                    change_reason=change_reason,
                                                )
                                            except (GroupApprovalError, AuditWriteError, OSError, ValueError, TypeError) as exc:
                                                print(
                                                    "Unable to record local group decision "
                                                    f"({type(exc).__name__})."
                                                )
                                                print("Check the audit log before retrying.")
                                            else:
                                                print("Local group decision recorded successfully in the audit log.")
                                                print(f"Saved Decision: {selected_decision.title()}")
                    else:
                        print("Decision selection cancelled. No decision was saved.")
        # Reopening is a separate, explicit audit-backed operation.
        # Decisions remain unchanged until an administrator saves a new one.
        if existing_review.status.value == "completed":
            print()
            try:
                reopen_choice = input(
                    "Reopen this completed LOCAL group approval review? [y/N]: "
                ).strip().casefold()
            except (EOFError, KeyboardInterrupt, OSError, StopIteration):
                reopen_choice = ""
            if reopen_choice in {"y", "yes"}:
                try:
                    reopening_admin = input(
                        "Administrator name for reopening (required): "
                    ).strip()
                except (EOFError, KeyboardInterrupt, OSError, StopIteration):
                    reopening_admin = ""
                if not reopening_admin:
                    print("Administrator name is required. Review was not reopened.")
                else:
                    try:
                        reopen_reason = input(
                            "Reason for reopening (required): "
                        ).strip()
                    except (EOFError, KeyboardInterrupt, OSError, StopIteration):
                        reopen_reason = ""
                    if not reopen_reason:
                        print("A reopening reason is required. Review was not reopened.")
                    else:
                        try:
                            reopen_group_approval_review(
                                existing_review,
                                administrator_name=reopening_admin,
                                reopen_reason=reopen_reason,
                            )
                        except (
                            GroupApprovalError,
                            AuditWriteError,
                            OSError,
                            ValueError,
                            TypeError,
                        ) as exc:
                            print(
                                "Unable to reopen local group approval review "
                                f"({type(exc).__name__})."
                            )
                            print("Check the audit log before retrying.")
                        else:
                            print("Local group approval review reopened successfully.")
                            print("Review Status: In Progress")
            else:
                print("Review reopening cancelled. Review remains completed.")
        # Completion is a separate, explicit local audit-backed operation.
        # Re-evaluate eligibility after any decision recorded above.
        if (
            getattr(existing_review, "can_complete", False)
            and existing_review.status.value == "in_progress"
            and not ("reopen_choice" in locals() and reopen_choice in {"y", "yes"})
        ):
            print()
            print("All groups have final decisions (Approved or Rejected).")
            try:
                complete_choice = input(
                    "Complete this LOCAL group approval review? [y/N]: "
                ).strip().casefold()
            except (EOFError, KeyboardInterrupt, OSError, StopIteration):
                complete_choice = ""
            if complete_choice in {"y", "yes"}:
                try:
                    completion_admin = input(
                        "Administrator name for completion (required): "
                    ).strip()
                except (EOFError, KeyboardInterrupt, OSError, StopIteration):
                    completion_admin = ""
                if not completion_admin:
                    print("Administrator name is required. Review was not completed.")
                else:
                    try:
                        complete_group_approval_review(
                            existing_review,
                            administrator_name=completion_admin,
                        )
                    except (
                        GroupApprovalError,
                        AuditWriteError,
                        OSError,
                        ValueError,
                        TypeError,
                    ) as exc:
                        print(
                            "Unable to complete local group approval review "
                            f"({type(exc).__name__})."
                        )
                        print("Check the audit log before retrying.")
                    else:
                        print("Local group approval review completed successfully.")
                        print("Review Status: Completed")
            else:
                print("Review completion cancelled. Review remains in progress.")
    print("No Google Workspace group memberships were changed.")


def view_group_approval_reporting_dashboard() -> None:
    """Display a read-only summary of locally audited group approval reviews."""
    print()
    print("GROUP APPROVAL REPORTING DASHBOARD (READ-ONLY)")
    print("=" * 60)

    try:
        report = generate_group_approval_report()
    except (GroupApprovalError, OSError, ValueError, TypeError) as exc:
        print(f"Unable to build group approval report ({type(exc).__name__}).")
        print("Verify the local audit history before retrying.")
        return

    if not report.reviews:
        print("No group approval reviews found.")
        return

    print("REVIEW SUMMARY")
    print("-" * 60)
    print(f"Total reviews: {report.total_reviews}")
    print(f"Completed reviews: {report.completed_reviews}")
    print(f"In-progress reviews: {report.in_progress_reviews}")
    print(f"Reviews with unresolved groups: {report.pending_reviews}")
    print(f"Reviews reopened at least once: {report.reopened_reviews}")
    print(f"Total reopenings: {report.total_reopenings}")
    print()
    print("GROUP DECISION SUMMARY")
    print("-" * 60)
    print(f"Total groups: {report.total_groups}")
    print(f"Approved: {report.approved}")
    print(f"Rejected: {report.rejected}")
    print(f"Deferred: {report.deferred}")
    print(f"Not reviewed: {report.not_reviewed}")
    print(f"Unresolved: {report.unresolved}")
    print()
    print("INDIVIDUAL REVIEW SUMMARIES")
    print("-" * 60)
    for number, review in enumerate(report.reviews, start=1):
        status = review.status.value.replace("_", " ").title()
        print(f"{number}. {review.employee_email}")
        print(f"   Onboarding ID: {review.onboarding_id}")
        print(f"   Status: {status}")
        print(f"   Groups: {review.total_groups}")
        print(
            f"   Decisions: {review.approved} approved, "
            f"{review.rejected} rejected, {review.deferred} deferred, "
            f"{review.not_reviewed} not reviewed"
        )
        print(f"   Unresolved: {review.unresolved}")
        print(f"   Times reopened: {review.reopen_count}")
        print()

    print("Reporting is local and read-only. No group memberships were changed.")



def export_group_approval_reporting_csv() -> None:
    """Export locally audited group reviews without changing audit history."""
    print()
    print("EXPORT GROUP APPROVAL REPORT TO CSV (READ-ONLY)")
    print("=" * 60)
    try:
        report = generate_group_approval_report()
    except (GroupApprovalError, OSError, ValueError, TypeError) as exc:
        print(f"Unable to build group approval report ({type(exc).__name__}).")
        print("Verify the local audit history before retrying.")
        return

    if not report.reviews:
        print("No group approval reviews found. No CSV was created.")
        return

    try:
        Path("reports").mkdir(parents=True, exist_ok=True)
        path = export_group_approval_report_csv(
            report, _audit_report_path("group_approval")
        )
    except (OSError, ValueError, TypeError) as exc:
        print(f"Unable to export group approval report ({type(exc).__name__}).")
        return

    print(f"Exported {report.total_reviews} group approval reviews to: {path}")
    print("Reporting is local and read-only. No group memberships were changed.")


def run_console() -> None:
    """Run the Shore IT Onboarding console."""
    while True:
        display_header()
        display_menu()

        selection = input("Select an option: ").strip()

        if selection == "1":
            create_new_onboarding()
        elif selection == "2":
            view_pending_onboardings()
        elif selection == "3":
            view_upcoming_hires()
        elif selection == "4":
            view_onboarding_history()
        elif selection == "5":
            update_status()
        elif selection == "6":
            view_audit_log()
        elif selection == "7":
            view_audit_summary()
        elif selection == "8":
            export_audit_events_report()
        elif selection == "9":
            export_audit_summary_report()
        elif selection == "10":
            manage_onboarding_checklist()
        elif selection == "11":
            view_onboarding_progress_dashboard()
        elif selection == "12":
            view_overdue_onboarding_alerts()
        elif selection == "13":
            review_group_recommendations()
        elif selection == "14":
            view_group_approval_reporting_dashboard()
        elif selection == "15":
            export_group_approval_reporting_csv()
        elif selection == "16":
            run_reporting_dashboard()
        elif selection == "17":
            print()
            print("Exiting Shore IT Onboarding.")
            print()
            break
        else:
            print()
            print("Invalid selection. Please choose 1 through 17.")

        if selection in {"1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "15"}:
            print()
            input("Press Enter to return to the main menu...")
