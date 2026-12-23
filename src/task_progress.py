"""Persistent completion tracking for Shore IT onboarding tasks.

Progress is keyed by permanent onboarding ID and deterministic task ID.
The storage file is local and should remain excluded from version control.
"""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.local_storage import atomic_write_bytes, regular_file_exists, strict_json_loads
from src.onboarding import OnboardingTask

PROGRESS_FILE = Path("data/task_progress.json")


def task_id(task: OnboardingTask) -> str:
    """Return a deterministic ID for a category/description pair."""
    key = json.dumps([task.category, task.description], ensure_ascii=False)
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]


def _validate_progress(data: Any) -> None:
    """Reject malformed entries anywhere in the snapshot before using it."""
    if not isinstance(data, dict):
        raise TypeError("Task progress file must contain a JSON object.")
    for onboarding_id, onboarding in data.items():
        if (not isinstance(onboarding_id, str) or not onboarding_id.strip()
                or not isinstance(onboarding, dict)):
            raise TypeError("Invalid onboarding progress entry")
        tasks = onboarding.get("tasks", {})
        if not isinstance(tasks, dict):
            raise TypeError("Invalid task progress entry")
        for identifier, entry in tasks.items():
            if (not isinstance(identifier, str) or not identifier.strip()
                    or not isinstance(entry, dict)
                    or not isinstance(entry.get("completed"), bool)):
                raise TypeError("Invalid saved task completion entry")
            # Legacy entries can omit timestamps. A present timestamp must be
            # a parseable, offset-aware ISO timestamp.
            if "updated_at" in entry:
                timestamp = entry["updated_at"]
                if (not isinstance(timestamp, str)
                        or datetime.fromisoformat(timestamp).utcoffset() is None):
                    raise ValueError("Invalid saved task update timestamp")


def load_task_progress(path: Path | None = None) -> dict[str, Any]:
    """Read progress without creating or changing the storage file."""
    target = path if path is not None else PROGRESS_FILE
    if not regular_file_exists(target):
        return {}
    data = strict_json_loads(target.read_text(encoding="utf-8"))
    _validate_progress(data)
    return data


def save_task_progress(data: dict[str, Any], path: Path | None = None) -> Path:
    """Atomically replace the progress file with validated JSON data."""
    target = path if path is not None else PROGRESS_FILE
    _validate_progress(data)
    # Do not use this public writer to silently replace unreadable data.
    load_task_progress(target)
    content = json.dumps(
        data, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False
    ) + "\n"
    _validate_progress(strict_json_loads(content))
    atomic_write_bytes(target, content.encode("utf-8"))
    return target


def set_task_completed(
    onboarding_id: str,
    task: OnboardingTask,
    completed: bool,
    path: Path | None = None,
) -> None:
    """Persist one task's completion state for one onboarding."""
    if not isinstance(onboarding_id, str) or not onboarding_id.strip():
        raise ValueError("onboarding_id is required")
    if not isinstance(completed, bool):
        raise TypeError("completed must be a boolean")
    data = load_task_progress(path)
    onboarding = data.setdefault(onboarding_id, {})
    tasks = onboarding.setdefault("tasks", {})
    tasks[task_id(task)] = {
        "completed": completed,
        "updated_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    save_task_progress(data, path)


def apply_task_progress(
    onboarding_id: str,
    tasks: list[OnboardingTask],
    path: Path | None = None,
) -> list[OnboardingTask]:
    """Apply saved completion states after validating the entire snapshot."""
    onboarding = load_task_progress(path).get(onboarding_id, {})
    saved_tasks = onboarding.get("tasks", {})
    for task in tasks:
        entry = saved_tasks.get(task_id(task))
        if entry is not None:
            task.completed = entry["completed"]
    return tasks


def calculate_task_progress(tasks: list[OnboardingTask]) -> dict[str, int]:
    """Return completed, total, and integer completion percentage."""
    total = len(tasks)
    completed = sum(task.completed for task in tasks)
    return {
        "completed": completed,
        "total": total,
        "percentage": round(completed * 100 / total) if total else 0,
    }
