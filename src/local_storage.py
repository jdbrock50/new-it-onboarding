"""Single-operator file persistence on a trusted local filesystem.

These non-following checks are not a lock or a defense against concurrent
path substitution. The configured storage root and its ancestors must be
controlled by the operator.
"""

import json
import os
import stat
import tempfile
from pathlib import Path
from typing import Any


def _unsafe_link(metadata: os.stat_result) -> bool:
    return stat.S_ISLNK(metadata.st_mode) or bool(
        getattr(metadata, "st_file_attributes", 0)
        & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _ordinary_parent(path: Path) -> None:
    try:
        metadata = path.parent.lstat()
    except FileNotFoundError:
        return
    if _unsafe_link(metadata) or not stat.S_ISDIR(metadata.st_mode):
        raise OSError("Storage directory must be an ordinary directory.")


def regular_file_exists(path: Path) -> bool:
    """Reject unsafe immediate directories and nonordinary destination files."""
    _ordinary_parent(path)
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return False
    if _unsafe_link(metadata) or not stat.S_ISREG(metadata.st_mode):
        raise OSError("Storage destination must be an ordinary file.")
    if metadata.st_nlink > 1:
        raise OSError("Storage destination must not have multiple hard links.")
    return True


def atomic_write_bytes(path: Path, content: bytes) -> None:
    """Synchronize a same-directory temporary file, close, then replace.

    A failed write or replacement leaves an existing destination intact.
    This is per-file atomicity, not cross-file or power-loss durability.
    """
    regular_file_exists(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    regular_file_exists(path)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=path.parent, prefix=f".{path.name}.",
            suffix=".tmp", delete=False,
        ) as handle:
            temporary = Path(handle.name)
            if handle.write(content) != len(content):
                raise OSError("Incomplete storage write.")
            handle.flush()
            os.fsync(handle.fileno())
        regular_file_exists(path)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object key.")
        result[key] = value
    return result


def _invalid_constant(value: str) -> None:
    raise ValueError("Nonstandard JSON numeric constant.")


def strict_json_loads(text: str) -> Any:
    """Reject ambiguous object keys and nonstandard numeric literals."""
    return json.loads(
        text, object_pairs_hook=_unique_object, parse_constant=_invalid_constant,
    )
