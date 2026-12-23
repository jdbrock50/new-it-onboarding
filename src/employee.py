"""Employee data model."""

from dataclasses import dataclass, field
from datetime import date
import json

from src.config import DEVICE_OPTIONS, GOOGLE_DOMAIN
from src.input_validation import clean_text, validate_email, validate_programs
from src.username import (
    append_numeric_suffix,
    generate_base_username,
    generate_middle_initial_username,
    validate_required_name,
)


@dataclass
class Employee:
    """Represent a new Shore employee."""

    first_name: str
    last_name: str
    job_title: str
    program: str
    location: str
    supervisor: str
    start_date: date
    personal_email: str
    device_needs: list[str] = field(default_factory=list)
    middle_name: str = ""
    employee_type: str = "Full-Time"
    department: str = ""
    additional_programs: list[str] = field(default_factory=list)

    @property
    def full_name(self) -> str:
        """Return the employee's full name."""

        if self.middle_name:
            return (
                f"{self.first_name} "
                f"{self.middle_name} "
                f"{self.last_name}"
            )

        return f"{self.first_name} {self.last_name}"

    @property
    def proposed_username(self) -> str:
        """Generate the employee's proposed Shore username."""

        return generate_base_username(
            self.first_name,
            self.last_name,
        )

    @property
    def proposed_shore_email(self) -> str:
        """Generate the employee's proposed Shore email address."""

        return f"{self.proposed_username}@{GOOGLE_DOMAIN}"

    @property
    def all_programs(self) -> list[str]:
        """Return unique programs, preserving their original order."""

        programs = []
        seen = set()

        for program in [self.program, *self.additional_programs]:
            cleaned = program.strip()
            key = cleaned.casefold()

            if cleaned and key not in seen:
                programs.append(cleaned)
                seen.add(key)

        return programs

    def username_with_middle_initial(self) -> str:
        """Generate an alternate username using the middle initial."""

        return generate_middle_initial_username(
            self.first_name,
            self.middle_name,
            self.last_name,
        )

    def username_with_number(self, number: int) -> str:
        """Generate an alternate username using a numeric suffix."""

        return append_numeric_suffix(self.proposed_username, number)

    def __str__(self) -> str:
        """Return a readable employee description."""

        devices = (
            ", ".join(self.device_needs)
            if self.device_needs
            else "None"
        )

        return (
            f"{self.full_name} | "
            f"{self.job_title} | "
            f"{self.program} | "
            f"{self.location} | "
            f"Start: {self.start_date} | "
            f"Devices: {devices}"
        )


def validate_new_employee(employee: Employee) -> None:
    """Validate new records without mutating names or historical employee models."""
    validate_required_name(employee.first_name, "First name")
    validate_required_name(employee.last_name, "Last name")
    clean_text(employee.middle_name, allow_empty=True)
    for value in (
        employee.job_title,
        employee.program,
        employee.location,
        employee.supervisor,
    ):
        clean_text(value)
    # Department is required by the interactive console but optional for
    # older programmatic Employee callers.
    clean_text(employee.department, allow_empty=True)
    validate_programs(employee.additional_programs)
    validate_email(employee.personal_email)
    if type(employee.start_date) is not date:
        raise ValueError("Start date must be a calendar date.")
    if not isinstance(employee.device_needs, list) or any(
        not isinstance(device, str) or device not in DEVICE_OPTIONS
        for device in employee.device_needs
    ):
        raise ValueError("Select only supported devices.")


def employee_from_history(record: dict[str, str]) -> Employee:
    """Reconstruct an employee from an existing history row."""
    devices = [item.strip() for item in record.get("devices", "").split(",")]
    try:
        additional_programs = json.loads(record.get("additional_programs") or "[]")
    except (ValueError, TypeError):
        additional_programs = []
    if not isinstance(additional_programs, list):
        additional_programs = []
    additional_programs = [
        value.strip() for value in additional_programs
        if isinstance(value, str) and value.strip()
    ]
    return Employee(
        first_name=record["first_name"],
        middle_name=record.get("middle_name", ""),
        last_name=record["last_name"],
        job_title=record["position"],
        program=record["program"],
        department=record.get("department", ""),
        additional_programs=additional_programs,
        location=record["location"],
        supervisor=record["supervisor"],
        start_date=date.fromisoformat(record["start_date"]),
        personal_email=record["personal_email"],
        device_needs=[item for item in devices if item and item.lower() != "none"],
    )
