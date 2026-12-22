"""Generate record-specific onboarding checklist files."""

from collections import defaultdict
from hashlib import sha256
import os
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile

from src.employee import Employee
from src.onboarding import OnboardingTask

OUTPUT_DIR = Path("output")

CATEGORY_ORDER = [
    "Accounts & Access",
    "Device",
    "Network",
    "Printing",
    "Software",
    "Security",
    "Needs Review",
    "Final Verification",
    "Employee Handoff",
]


def checklist_filename(onboarding_id: str) -> str:
    """Derive a portable filename from a permanent onboarding identifier.

    Hash the entire canonical identifier, including legacy non-UUID IDs.
    Employee names, email addresses, and raw ID characters never become paths.
    """
    if not isinstance(onboarding_id, str) or not onboarding_id.strip():
        raise ValueError("A nonblank onboarding ID is required for checklist output.")
    digest = sha256(onboarding_id.strip().encode("utf-8")).hexdigest()
    return f"onboarding_{digest}.txt"


def _is_unsafe_link(metadata: os.stat_result) -> bool:
    """Identify symbolic links and Windows reparse points without following them."""
    return stat.S_ISLNK(metadata.st_mode) or bool(
        getattr(metadata, "st_file_attributes", 0)
        & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _validate_destination(path: Path) -> bool:
    """Return whether a regular, unlinked destination exists; reject other types."""
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return False

    if _is_unsafe_link(metadata) or not stat.S_ISREG(metadata.st_mode):
        raise OSError("Checklist destination must be an ordinary file.")
    if metadata.st_nlink > 1:
        raise OSError("Checklist destination must not have multiple hard links.")
    return True


def _write_checklist(path: Path, text: str, *, replace_existing: bool) -> None:
    """Write via a private temporary file and replace only after a successful write.

    The output directory and its ancestors must be controlled by the operator.
    These checks are not a defense against concurrent directory substitution.
    """
    if _validate_destination(path) and not replace_existing:
        raise FileExistsError("Checklist already exists for this onboarding ID.")
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w",
            dir=path.parent,
            prefix=".checklist-",
            suffix=".tmp",
            encoding="utf-8",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())

        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def create_checklist(
    employee: Employee,
    tasks: list[OnboardingTask],
    shore_email: str | None = None,
    *,
    onboarding_id: str,
    replace_existing: bool = True,
) -> Path:
    """Create or regenerate one onboarding's UTF-8 text checklist."""

    filename = checklist_filename(onboarding_id)
    OUTPUT_DIR.mkdir(exist_ok=True)
    metadata = OUTPUT_DIR.lstat()
    if _is_unsafe_link(metadata) or not stat.S_ISDIR(metadata.st_mode):
        raise OSError("Checklist output directory must be an ordinary directory.")

    output_path = OUTPUT_DIR / filename

    resolved_email = (
        shore_email
        or employee.proposed_shore_email
    )

    lines = [
        "SHORE EDUCATIONAL COLLABORATIVE",
        "NEW EMPLOYEE IT ONBOARDING",
        "=" * 40,
        "",
        f"Employee: {employee.full_name}",
        f"Position: {employee.job_title}",
        f"Program/Department: {employee.program}",
        f"Location: {employee.location}",
        f"Supervisor: {employee.supervisor}",
        f"Start Date: {employee.start_date}",
        f"Personal Email: {employee.personal_email}",
        f"Shore Email: {resolved_email}",
        f"Device Needs: {', '.join(employee.device_needs) or 'None'}",
        "",
    ]

    grouped_tasks: dict[str, list[OnboardingTask]] = defaultdict(list)

    for task in tasks:
        grouped_tasks[task.category].append(task)

    for category in CATEGORY_ORDER:
        category_tasks = grouped_tasks.get(category)

        if not category_tasks:
            continue

        lines.extend(
            [
                category.upper(),
                "-" * len(category),
            ]
        )

        for task in category_tasks:
            checkbox = "[X]" if task.completed else "[ ]"
            lines.append(f"{checkbox} {task.description}")

        lines.append("")

    _write_checklist(output_path, "\n".join(lines), replace_existing=replace_existing)

    return output_path
