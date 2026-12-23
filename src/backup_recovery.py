"""Operator-controlled, offline snapshots of the three authoritative stores.

Backups contain sensitive plaintext. Use a trusted, access-controlled, encrypted
destination and stop all writers before creating a snapshot. Verification
checks byte integrity, not authenticity or business-level consistency.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
from datetime import UTC, datetime
from pathlib import Path

from src.local_storage import regular_file_exists, strict_json_loads


RECORD_FILES = (
    "onboarding_history.csv",
    "onboarding_audit.jsonl",
    "task_progress.json",
)
FORMAT_VERSION = 1
MANIFEST_NAME = "manifest.json"
MAX_RECORD_BYTES = 32 * 1024 * 1024
MAX_MANIFEST_BYTES = 16 * 1024
INSTALLATION_ROOT = Path(__file__).resolve().parent.parent


class BackupError(ValueError):
    """A snapshot is incomplete, unsafe, invalid, or outside its limits."""


def _ordinary_directory(path: Path) -> None:
    metadata = path.lstat()
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or getattr(metadata, "st_file_attributes", 0)
        & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise BackupError("Snapshot directories must be ordinary directories.")


def _read_file(path: Path, limit: int) -> bytes:
    if not regular_file_exists(path):
        raise BackupError("A required snapshot file is missing.")
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise BackupError("Snapshot file exceeds its supported size limit.")
    return data


def _fingerprint(data: bytes) -> dict:
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def _manifest(records: dict[str, bytes]) -> dict:
    return {
        "format_version": FORMAT_VERSION,
        "created_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "records": {
            name: _fingerprint(records[name]) if name in records else None
            for name in RECORD_FILES
        },
    }


def _validated_manifest(raw: bytes) -> dict:
    try:
        manifest = strict_json_loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise BackupError("Snapshot manifest is not valid JSON.") from None
    if not isinstance(manifest, dict) or set(manifest) != {
        "format_version", "created_at", "records",
    }:
        raise BackupError("Invalid snapshot manifest schema.")
    if (
        type(manifest["format_version"]) is not int
        or manifest["format_version"] != FORMAT_VERSION
    ):
        raise BackupError("Unsupported snapshot format version.")
    created_at = manifest["created_at"]
    if not isinstance(created_at, str):
        raise BackupError("Invalid snapshot timestamp.")
    try:
        timestamp = datetime.strptime(created_at, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise BackupError("Invalid snapshot timestamp.") from None
    if timestamp.strftime("%Y-%m-%dT%H:%M:%SZ") != created_at:
        raise BackupError("Invalid snapshot timestamp.")

    records = manifest["records"]
    if not isinstance(records, dict) or set(records) != set(RECORD_FILES):
        raise BackupError("Invalid snapshot record inventory.")
    if all(value is None for value in records.values()):
        raise BackupError("A snapshot must contain at least one record file.")
    for entry in records.values():
        if entry is None:
            continue
        if not isinstance(entry, dict) or set(entry) != {"size", "sha256"}:
            raise BackupError("Invalid snapshot record metadata.")
        if type(entry["size"]) is not int or not 0 <= entry["size"] <= MAX_RECORD_BYTES:
            raise BackupError("Invalid snapshot record size.")
        if not isinstance(entry["sha256"], str) or not re.fullmatch(
            r"[0-9a-f]{64}", entry["sha256"],
        ):
            raise BackupError("Invalid snapshot record digest.")
    return manifest


def _read_snapshot(backup: Path) -> tuple[bytes, dict[str, bytes]]:
    _ordinary_directory(backup)
    if {entry.name for entry in backup.iterdir()} != {MANIFEST_NAME, "data"}:
        raise BackupError("Unexpected or missing snapshot entries.")
    manifest_bytes = _read_file(backup / MANIFEST_NAME, MAX_MANIFEST_BYTES)
    manifest = _validated_manifest(manifest_bytes)

    data_dir = backup / "data"
    _ordinary_directory(data_dir)
    expected = {
        name for name, entry in manifest["records"].items() if entry is not None
    }
    if {entry.name for entry in data_dir.iterdir()} != expected:
        raise BackupError("Snapshot files do not match the manifest.")
    records = {}
    for name in sorted(expected):
        data = _read_file(data_dir / name, MAX_RECORD_BYTES)
        if _fingerprint(data) != manifest["records"][name]:
            raise BackupError("Snapshot record integrity check failed.")
        records[name] = data
    return manifest_bytes, records


def _new_destination(destination: Path, *protected_roots: Path) -> Path:
    # Resolve the existing parent for containment checks, but never resolve
    # the final component: an existing file, directory or link must fail.
    _ordinary_directory(destination.parent)
    target = destination.parent.resolve(strict=True) / destination.name
    for root in protected_roots:
        if target.is_relative_to(root.resolve(strict=True)):
            raise BackupError("Destination must be outside protected directories.")
    return target


def _write_new_file(path: Path, data: bytes) -> None:
    with path.open("xb") as handle:
        if handle.write(data) != len(data):
            raise OSError("Incomplete snapshot write.")
        handle.flush()
        os.fsync(handle.fileno())


def _publish_snapshot(
    destination: Path, manifest: bytes, records: dict[str, bytes],
) -> None:
    # Exclusive directory creation is the ownership boundary for cleanup.
    # Never replace an existing destination, even if it is empty.
    destination.mkdir(mode=0o700, exist_ok=False)
    try:
        data_dir = destination / "data"
        data_dir.mkdir(mode=0o700)
        for name, data in records.items():
            _write_new_file(data_dir / name, data)
        # Write the manifest last; a partial directory is not a valid backup.
        _write_new_file(destination / MANIFEST_NAME, manifest)
        # Confirm the actual stored snapshot before returning success.
        _read_snapshot(destination)
    except (OSError, ValueError, RecursionError):
        shutil.rmtree(destination, ignore_errors=True)
        raise


def create_backup(source_root: Path, destination: Path) -> int:
    """Copy only the named data stores into a new, verified directory."""
    _ordinary_directory(source_root)
    data_dir = source_root / "data"
    _ordinary_directory(data_dir)
    target = _new_destination(destination, source_root, INSTALLATION_ROOT)
    records = {}
    for name in RECORD_FILES:
        path = data_dir / name
        if regular_file_exists(path):
            records[name] = _read_file(path, MAX_RECORD_BYTES)
    if not records:
        raise BackupError("No authoritative record files were found.")
    manifest = (
        json.dumps(_manifest(records), indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    _publish_snapshot(target, manifest, records)
    return len(records)


def verify_backup(backup: Path) -> int:
    """Verify manifest, inventory, limits, and every file's digest."""
    _, records = _read_snapshot(backup)
    return len(records)


def stage_recovery(backup: Path, destination: Path, *, live_root: Path) -> int:
    """Stage verified bytes in a new directory; never modify the live stores."""
    _ordinary_directory(live_root)
    manifest, records = _read_snapshot(backup)
    target = _new_destination(destination, backup, live_root, INSTALLATION_ROOT)
    _publish_snapshot(target, manifest, records)
    return len(records)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="Create a verified data snapshot.")
    create.add_argument("--source", type=Path, default=Path.cwd())
    create.add_argument("--destination", type=Path, required=True)
    verify = commands.add_parser("verify", help="Verify a snapshot without writing.")
    verify.add_argument("--backup", type=Path, required=True)
    stage = commands.add_parser("stage", help="Stage recovery in a new directory.")
    stage.add_argument("--backup", type=Path, required=True)
    stage.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args(argv)

    try:
        if args.command == "create":
            count = create_backup(args.source, args.destination)
            print(f"Backup created and verified: {count} record file(s).")
        elif args.command == "verify":
            count = verify_backup(args.backup)
            print(f"Backup verified: {count} record file(s).")
        else:
            count = stage_recovery(
                args.backup, args.destination, live_root=Path.cwd(),
            )
            print(f"Recovery staged and verified: {count} record file(s).")
            print("Live records were NOT replaced.")
    except BackupError as exc:
        print(f"Backup/recovery operation failed: {exc}")
        return 1
    except (OSError, ValueError, RecursionError):
        # Do not echo paths or raw operating-system exception details.
        print("Backup/recovery operation failed: review paths and storage access.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
