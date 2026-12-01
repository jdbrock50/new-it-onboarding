
"""Read-only discovery of locally generated CSV reports."""

import re
import stat
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

DEFAULT_REPORTS_DIRECTORY = Path("reports")


class ReportType(StrEnum):
    """Supported CSV report categories."""

    AUDIT_EVENTS = "audit_events"
    AUDIT_SUMMARY = "audit_summary"
    GROUP_APPROVAL = "audit_group_approval"


REPORT_FILENAME_PATTERN = re.compile(
    r"(?P<report_type>"
    r"audit_events|audit_summary|audit_group_approval"
    r")_"
    r"(?P<timestamp>[0-9]{8}_[0-9]{6}_[0-9]{6})"
    r"\.csv"
)


@dataclass(frozen=True, slots=True)
class ReportFile:
    """Immutable metadata describing an existing report."""

    filename: str
    path: Path
    report_type: ReportType
    generated_at: datetime
    size_bytes: int


def _is_unsafe_link(metadata) -> bool:
    """Identify symbolic links and Windows reparse points."""
    if stat.S_ISLNK(metadata.st_mode):
        return True

    attributes = getattr(metadata, "st_file_attributes", 0)
    reparse_flag = getattr(
        stat,
        "FILE_ATTRIBUTE_REPARSE_POINT",
        0x400,
    )

    return bool(attributes & reparse_flag)


def _parse_report_filename(
    filename: str,
) -> tuple[ReportType, datetime] | None:
    """Extract a supported report category and UTC timestamp."""
    match = REPORT_FILENAME_PATTERN.fullmatch(filename)

    if match is None:
        return None

    try:
        report_type = ReportType(match.group("report_type"))

        generated_at = datetime.strptime(
            match.group("timestamp"),
            "%Y%m%d_%H%M%S_%f",
        ).replace(tzinfo=UTC)

    except ValueError:
        return None

    return report_type, generated_at


def discover_reports(
    reports_directory: str | Path = DEFAULT_REPORTS_DIRECTORY,
) -> list[ReportFile]:
    """Discover supported reports without reading or modifying contents.

    Only regular CSV files directly inside the supplied reports directory
    are included.

    Symbolic links, Windows reparse points, nested directories, unrelated
    files, and invalid report filenames are excluded.

    Missing directories return an empty inventory. Invalid or inaccessible
    directories raise an exception.

    Results are sorted by generation timestamp, newest first.
    """
    directory = Path(reports_directory)

    try:
        directory_metadata = directory.lstat()
    except FileNotFoundError:
        return []

    if _is_unsafe_link(directory_metadata):
        raise ValueError(
            "Reports directory must not be a symbolic link "
            "or Windows reparse point."
        )

    if not stat.S_ISDIR(directory_metadata.st_mode):
        raise NotADirectoryError(
            f"Reports path is not a directory: {directory}"
        )

    reports: list[ReportFile] = []

    for path in directory.iterdir():
        parsed = _parse_report_filename(path.name)

        if parsed is None:
            continue

        try:
            metadata = path.lstat()
        except FileNotFoundError:
            # A report may disappear during directory enumeration.
            continue

        if _is_unsafe_link(metadata):
            continue

        if not stat.S_ISREG(metadata.st_mode):
            continue

        report_type, generated_at = parsed

        reports.append(
            ReportFile(
                filename=path.name,
                path=path,
                report_type=report_type,
                generated_at=generated_at,
                size_bytes=metadata.st_size,
            )
        )

    return sorted(
        reports,
        key=lambda report: (
            report.generated_at,
            report.filename,
        ),
        reverse=True,
    )
