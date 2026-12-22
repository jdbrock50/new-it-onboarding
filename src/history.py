
"""Store and retrieve employee onboarding history."""

import csv
import json
import os
from tempfile import NamedTemporaryFile
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

from src.audit import AuditWriteError, record_audit_event
from src.config import GOOGLE_DOMAIN
from src.employee import Employee, employee_from_history, validate_new_employee
from src.input_validation import clean_text, validate_email
from src.onboarding import generate_onboarding_tasks
from src.task_progress import apply_task_progress
from src.username import RESERVED_USERNAMES

DATA_DIR = Path("data")
HISTORY_FILE = DATA_DIR / "onboarding_history.csv"

FIELDNAMES = [
    "created_at",
    "updated_at",
    "first_name",
    "middle_name",
    "last_name",
    "position",
    "program",
    "location",
    "supervisor",
    "start_date",
    "personal_email",
    "shore_email",
    "devices",
    "status",
    "onboarding_id",
    "department",
    "additional_programs",
]

STATUS_TRANSITIONS = {
    "Pending": frozenset({"In Progress", "Cancelled"}),
    "In Progress": frozenset({"Completed", "Cancelled"}),
    "Completed": frozenset({"In Progress"}),
    "Cancelled": frozenset({"Pending"}),
}
VALID_STATUSES = frozenset(STATUS_TRANSITIONS)
ACTIVE_STATUSES = frozenset({"Pending", "In Progress"})


class StatusPolicyError(ValueError):
    """An invalid, stale, or inadmissible status change."""


class StatusWriteError(OSError):
    """A status history write failed after audit authorization."""


class StatusOutcomeAuditError(AuditWriteError):
    """History was written, but the successful outcome audit was not saved."""


def validate_status_transition(current_status: str, new_status: str) -> None:
    """Enforce the local onboarding lifecycle, including deliberate reopening."""
    if not isinstance(new_status, str) or new_status not in VALID_STATUSES:
        raise StatusPolicyError("Invalid onboarding status.")
    if not isinstance(current_status, str) or current_status not in VALID_STATUSES:
        raise StatusPolicyError("Current onboarding status is invalid.")
    if current_status == new_status:
        raise StatusPolicyError("Onboarding is already in the requested status.")
    if new_status not in STATUS_TRANSITIONS[current_status]:
        raise StatusPolicyError("This status transition is not allowed.")


def current_timestamp() -> str:
    """Return the current UTC timestamp."""

    return datetime.now(UTC).isoformat(timespec="seconds")


def save_onboarding_record(
    employee: Employee,
    shore_email: str | None = None,
    onboarding_id: str | None = None,
) -> Path:
    """Save an employee onboarding record to CSV.

    Reuse an explicitly supplied onboarding ID, or generate a new UUID
    when the caller does not provide one.
    """

    validate_new_employee(employee)
    if shore_email is not None and not isinstance(shore_email, str):
        raise ValueError("Shore email must be text.")
    resolved_email = validate_email(shore_email or employee.proposed_shore_email)
    local, domain = resolved_email.rsplit("@", maxsplit=1)
    if domain.lower() != GOOGLE_DOMAIN.lower() or local.lower() in RESERVED_USERNAMES:
        raise ValueError("A valid, nonreserved Shore email address is required.")

    DATA_DIR.mkdir(exist_ok=True)

    file_exists = HISTORY_FILE.exists()
    timestamp = current_timestamp()

    resolved_onboarding_id = (
        str(uuid4()) if onboarding_id is None else onboarding_id
    )

    record = {
        "created_at": timestamp,
        "updated_at": timestamp,
        "first_name": employee.first_name,
        "middle_name": employee.middle_name,
        "last_name": employee.last_name,
        "position": employee.job_title,
        "program": employee.program,
        "location": employee.location,
        "supervisor": employee.supervisor,
        "start_date": employee.start_date.isoformat(),
        "personal_email": employee.personal_email,
        "shore_email": resolved_email,
        "devices": ", ".join(employee.device_needs),
        "status": "Pending",
        "onboarding_id": resolved_onboarding_id,
        "department": employee.department,
        "additional_programs": json.dumps(
            employee.additional_programs,
            ensure_ascii=False,
        ),
    }

    if file_exists:
        ensure_current_schema()

    with HISTORY_FILE.open(
        "a",
        newline="",
        encoding="utf-8",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=FIELDNAMES,
        )

        if not file_exists:
            writer.writeheader()

        writer.writerow(record)

    return HISTORY_FILE


def load_onboarding_history() -> list[dict[str, str]]:
    """Load all onboarding history records."""

    if not HISTORY_FILE.exists():
        return []

    with HISTORY_FILE.open(
        newline="",
        encoding="utf-8",
    ) as file:
        return list(csv.DictReader(file))


def write_onboarding_history(
    records: list[dict[str, str]],
) -> Path:
    """Write the CSV through a same-directory temporary file and atomic replacement."""
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w", newline="", encoding="utf-8", dir=HISTORY_FILE.parent,
            prefix=f".{HISTORY_FILE.name}.", suffix=".tmp", delete=False,
        ) as file:
            temporary = Path(file.name)
            writer = csv.DictWriter(
                file,
                fieldnames=FIELDNAMES,
                extrasaction="ignore",
            )
            writer.writeheader()
            for record in records:
                complete_record = {
                    field: record.get(field, "")
                    for field in FIELDNAMES
                }
                writer.writerow(complete_record)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, HISTORY_FILE)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return HISTORY_FILE


def ensure_current_schema() -> None:
    """Upgrade history records with stable IDs and current columns."""

    if not HISTORY_FILE.exists():
        return

    records = load_onboarding_history()

    with HISTORY_FILE.open(
        newline="",
        encoding="utf-8",
    ) as file:
        reader = csv.DictReader(file)
        existing_fields = reader.fieldnames or []

    needs_rewrite = existing_fields != FIELDNAMES
    existing_ids: set[str] = set()

    for record in records:
        if not record.get("updated_at"):
            record["updated_at"] = record.get("created_at", "")
            needs_rewrite = True

        onboarding_id = (record.get("onboarding_id") or "").strip()
        if not onboarding_id or onboarding_id in existing_ids:
            onboarding_id = str(uuid4())
            record["onboarding_id"] = onboarding_id
            needs_rewrite = True

        existing_ids.add(onboarding_id)

    if needs_rewrite:
        write_onboarding_history(records)


def get_existing_usernames() -> set[str]:
    """Return Shore usernames stored in onboarding history."""

    records = load_onboarding_history()
    usernames = set()

    domain_suffix = f"@{GOOGLE_DOMAIN}".lower()

    for record in records:
        shore_email = record.get(
            "shore_email",
            "",
        ).strip().lower()

        if not shore_email:
            continue

        if shore_email.endswith(domain_suffix):
            username = shore_email[
                : -len(domain_suffix)
            ]

            if username:
                usernames.add(username)

    return usernames


def get_pending_onboardings() -> list[dict[str, str]]:
    """Return onboarding records that are not finished."""

    records = load_onboarding_history()

    return [
        record
        for record in records
        if record.get("status") in {"Pending", "In Progress"}
    ]


def get_upcoming_hires(
    today: date | None = None,
) -> list[dict[str, str]]:
    """Return hires whose start date is today or later."""

    if today is None:
        today = datetime.now(UTC).date()

    records = load_onboarding_history()
    upcoming = []

    for record in records:
        start_date_value = record.get("start_date", "")

        try:
            start_date = date.fromisoformat(start_date_value)
        except ValueError:
            continue

        if (
            start_date >= today
            and record.get("status") != "Cancelled"
        ):
            upcoming.append(record)

    return sorted(
        upcoming,
        key=lambda record: record["start_date"],
    )


def _required_checklist_count(record: dict[str, str], onboarding_id: str) -> int:
    """Fail closed unless the canonical current required task set is complete."""
    try:
        employee = employee_from_history(record)
        tasks = generate_onboarding_tasks(employee, shore_email=record["shore_email"])
        apply_task_progress(onboarding_id, tasks)
    except (KeyError, OSError, TypeError, ValueError) as exc:
        raise StatusPolicyError("Unable to verify saved required checklist tasks.") from exc

    required = [task for task in tasks if task.required]
    if not required or any(task.completed is not True for task in required):
        raise StatusPolicyError(
            "Complete all required checklist tasks before marking onboarding Completed."
        )
    return len(required)


def update_onboarding_status(
    expected_record: dict[str, str],
    new_status: str,
    *,
    administrator_name: str,
    change_reason: str,
) -> dict[str, str]:
    """Perform one audited change against a stable, still-current history record.

    The history file and audit log are separate stores; authorization is
    mandatory and a failed post-write audit is explicitly distinguishable.
    The caller must use trusted, single-operator local storage.
    """
    if not isinstance(expected_record, dict):
        raise StatusPolicyError("A selected onboarding record is required.")
    validate_status_transition(expected_record.get("status", ""), new_status)
    try:
        onboarding_id = clean_text(expected_record.get("onboarding_id", ""))
        administrator = clean_text(administrator_name)
        reason = clean_text(change_reason)
    except ValueError as exc:
        raise StatusPolicyError("A valid onboarding ID, administrator and reason are required.") from exc

    # Read the exact current CSV schema without invoking the legacy repair path.
    # A duplicate header can otherwise collapse distinct columns into one key.
    with HISTORY_FILE.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file, strict=True)
        if reader.fieldnames != FIELDNAMES:
            raise StatusPolicyError("History schema or record content requires review before updating status.")
        records = list(reader)
    if any(
        set(record) != set(FIELDNAMES)
        or any(not isinstance(value, str) for value in record.values())
        for record in records
    ):
        raise StatusPolicyError("History schema or record content requires review before updating status.")
    matches = [
        record for record in records
        if record["onboarding_id"].strip() == onboarding_id
    ]
    if len(matches) != 1 or matches[0] != expected_record:
        raise StatusPolicyError("Selected onboarding is missing, ambiguous, or changed. Select it again.")
    record = matches[0]
    try:
        shore_email = validate_email(record["shore_email"])
    except ValueError as exc:
        raise StatusPolicyError("The selected record has an invalid Shore email.") from exc
    local, domain = shore_email.rsplit("@", maxsplit=1)
    if domain.lower() != GOOGLE_DOMAIN.lower() or local.lower() in RESERVED_USERNAMES:
        raise StatusPolicyError("The selected record has an invalid Shore identity.")

    details: dict[str, object] = {
        "change_id": str(uuid4()),
        "onboarding_id": onboarding_id,
        "previous_status": record["status"],
        "new_status": new_status,
        "previous_updated_at": record["updated_at"],
        "administrator_name": administrator,
        "change_reason": reason,
    }
    if new_status == "Completed":
        details["required_tasks_completed"] = _required_checklist_count(
            record, onboarding_id
        )

    updated_at = current_timestamp()

    # A durable authorization must precede any history mutation.
    record_audit_event(
        "onboarding_status_change_authorized",
        employee_email=shore_email,
        details=details,
    )
    record["status"] = new_status
    record["updated_at"] = updated_at
    try:
        write_onboarding_history(records)
    except (OSError, TypeError, ValueError, csv.Error) as exc:
        try:
            record_audit_event(
                "onboarding_status_change_failed",
                employee_email=shore_email,
                details={**details, "error_type": type(exc).__name__},
            )
        except AuditWriteError:
            raise StatusWriteError("History write and failure audit could not be completed.") from exc
        raise StatusWriteError("History write failed after authorization.") from exc

    try:
        record_audit_event(
            "onboarding_status_changed",
            employee_email=shore_email,
            details={**details, "updated_at": record["updated_at"]},
        )
    except AuditWriteError as exc:
        raise StatusOutcomeAuditError("Status saved but outcome audit failed.") from exc
    return record
