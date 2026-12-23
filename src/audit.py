"""Logically append-only audit logging for employee onboarding."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.local_storage import atomic_write_bytes, regular_file_exists, strict_json_loads

DATA_DIR = Path("data")
AUDIT_FILE = DATA_DIR / "onboarding_audit.jsonl"


class AuditWriteError(RuntimeError):
    """Raised when an onboarding audit event cannot be saved."""


def current_timestamp() -> str:
    """Return the current UTC timestamp."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def _read_snapshot() -> bytes:
    if not regular_file_exists(AUDIT_FILE):
        return b""
    return AUDIT_FILE.read_bytes()


def _parse_snapshot(content: bytes) -> list[dict[str, Any]]:
    events = []
    # Split only at actual JSONL delimiters, not Unicode line separators.
    for line in content.decode("utf-8").split("\n"):
        if line.strip():
            event = strict_json_loads(line)
            if not isinstance(event, dict):
                raise ValueError("Audit events must be JSON objects.")
            events.append(event)
    return events


def record_audit_event(
    event_type: str,
    *,
    employee_email: str,
    details: dict[str, Any] | None = None,
) -> Path:
    """Preserve the existing bytes and atomically add one structured event.

    Reject an unreadable or ambiguous prior log instead of silently appending
    to it. This is designed for one local operator, not concurrent writers.
    """
    event = {
        "timestamp": current_timestamp(),
        "event_type": event_type,
        "employee_email": employee_email,
        "details": details if details is not None else {},
    }

    try:
        if not isinstance(event["details"], dict):
            raise TypeError("Audit details must be a JSON object.")
        encoded = (
            json.dumps(event, ensure_ascii=False, sort_keys=True, allow_nan=False)
            + "\n"
        ).encode("utf-8")
        # Validate the exact serialized data, including coerced JSON keys.
        _parse_snapshot(encoded)
        prior = _read_snapshot()
        _parse_snapshot(prior)
        separator = b"\n" if prior and not prior.endswith(b"\n") else b""
        atomic_write_bytes(AUDIT_FILE, prior + separator + encoded)
    except (OSError, TypeError, ValueError) as exc:
        raise AuditWriteError("Unable to save onboarding audit event.") from exc
    return AUDIT_FILE


def load_audit_events() -> list[dict[str, Any]]:
    """Read a validated snapshot without creating or changing the audit file."""
    return _parse_snapshot(_read_snapshot())
