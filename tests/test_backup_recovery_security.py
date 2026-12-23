"""Fictional-data backup, integrity validation, and isolated recovery tests."""

import contextlib
import io
import json
import os
import runpy
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from src import backup_recovery as backup


class TestBackupRecoverySecurity(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.live = self.root / "fictional-live"
        self.data = self.live / "data"
        self.data.mkdir(parents=True)
        self.snapshot = self.root / "snapshot"
        self.recovery = self.root / "recovery"
        self.records = {
            "onboarding_history.csv": b"fictional_header\r\nfictional_record\r\n",
            "onboarding_audit.jsonl": b'{"event_type":"fictional_event"}\n',
            "task_progress.json": b"{}\n",
        }
        for name, data in self.records.items():
            (self.data / name).write_bytes(data)

    def create(self):
        return backup.create_backup(self.live, self.snapshot)

    def stage(self):
        return backup.stage_recovery(
            self.snapshot, self.recovery, live_root=self.live,
        )

    def manifest(self):
        return json.loads((self.snapshot / backup.MANIFEST_NAME).read_bytes())

    def write_manifest(self, manifest):
        (self.snapshot / backup.MANIFEST_NAME).write_text(
            json.dumps(manifest), encoding="utf-8",
        )

    def assert_live_unchanged(self):
        for name, content in self.records.items():
            self.assertEqual((self.data / name).read_bytes(), content)

    def test_create_verify_and_stage_preserve_exact_bytes_and_exclude_other_files(self):
        for name in (
            "credentials/fictional-key.json", "logs/app.log",
            "reports/audit.csv", "output/onboarding_example.txt",
            "data/unrelated.json", ".env", "requirements.txt",
        ):
            path = self.live / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"do not include")
        self.assertEqual(self.create(), 3)
        self.assertEqual(backup.verify_backup(self.snapshot), 3)
        self.assertEqual(self.stage(), 3)
        for location in (self.snapshot, self.recovery):
            self.assertEqual(
                {p.name for p in location.iterdir()}, {"manifest.json", "data"},
            )
            self.assertEqual(
                {p.name for p in (location / "data").iterdir()}, set(self.records),
            )
            for name, content in self.records.items():
                self.assertEqual((location / "data" / name).read_bytes(), content)
        self.assertEqual(
            (self.snapshot / "manifest.json").read_bytes(),
            (self.recovery / "manifest.json").read_bytes(),
        )
        self.assert_live_unchanged()

    def test_partial_source_inventory_records_absence_without_creating_missing_files(self):
        (self.data / "task_progress.json").unlink()
        self.assertEqual(self.create(), 2)
        self.assertIsNone(self.manifest()["records"]["task_progress.json"])
        self.assertEqual(backup.verify_backup(self.snapshot), 2)
        self.assertEqual(self.stage(), 2)
        self.assertFalse((self.recovery / "data/task_progress.json").exists())
        self.assertFalse((self.data / "task_progress.json").exists())

    def test_empty_file_is_preserved(self):
        name = "onboarding_audit.jsonl"
        (self.data / name).write_bytes(b"")
        self.create()
        self.stage()
        self.assertEqual((self.recovery / "data" / name).read_bytes(), b"")

    def test_empty_source_refused(self):
        for name in self.records:
            (self.data / name).unlink()
        with self.assertRaisesRegex(backup.BackupError, "No authoritative"):
            self.create()
        self.assertFalse(self.snapshot.exists())

    def test_missing_data_directory_refused(self):
        self.data.rename(self.live / "renamed")
        with self.assertRaises(OSError):
            self.create()
        self.assertFalse(self.snapshot.exists())

    def test_invalid_source_or_destination_parent(self):
        file = self.root / "file"
        file.write_bytes(b"sentinel")
        with self.assertRaises(backup.BackupError):
            backup.create_backup(file, self.snapshot)
        with self.assertRaises((OSError, backup.BackupError)):
            backup.create_backup(self.live, file / "snapshot")
        with self.assertRaises(OSError):
            backup.create_backup(self.live, self.root / "absent" / "snapshot")
        self.assertEqual(file.read_bytes(), b"sentinel")

    def test_existing_destination_file_or_directory_is_unchanged(self):
        self.snapshot.write_bytes(b"sentinel")
        with self.assertRaises(FileExistsError):
            self.create()
        self.assertEqual(self.snapshot.read_bytes(), b"sentinel")
        self.snapshot.unlink()
        self.snapshot.mkdir()
        marker = self.snapshot / "marker"
        marker.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            self.create()
        self.assertEqual(marker.read_bytes(), b"existing")

    def test_new_destination_inside_protected_source_or_backup_refused(self):
        with self.assertRaisesRegex(backup.BackupError, "outside"):
            backup.create_backup(self.live, self.live / "backup")
        self.create()
        for target in (self.live / "restore", self.snapshot / "restore"):
            with self.subTest(target=target):
                with self.assertRaisesRegex(backup.BackupError, "outside"):
                    backup.stage_recovery(self.snapshot, target, live_root=self.live)
                self.assertFalse(target.exists())
        self.assert_live_unchanged()

    def test_installed_project_root_protected_even_with_alternate_source(self):
        fake_installation = self.root / "installation"
        fake_installation.mkdir()
        with patch.object(backup, "INSTALLATION_ROOT", fake_installation):
            with self.assertRaises(backup.BackupError):
                backup.create_backup(self.live, fake_installation / "backup")
            self.create()
            with self.assertRaises(backup.BackupError):
                backup.stage_recovery(
                    self.snapshot, fake_installation / "restore", live_root=self.live,
                )

    def test_stage_existing_destination_refused(self):
        self.create()
        self.recovery.mkdir()
        marker = self.recovery / "sentinel"
        marker.write_bytes(b"preserve")
        with self.assertRaises(FileExistsError):
            self.stage()
        self.assertEqual(marker.read_bytes(), b"preserve")
        self.assert_live_unchanged()

    def test_size_limit_refuses_oversized_source(self):
        with patch.object(backup, "MAX_RECORD_BYTES", 2):
            with self.assertRaisesRegex(backup.BackupError, "size limit"):
                self.create()
        self.assertFalse(self.snapshot.exists())

    def test_manifest_size_limit(self):
        self.create()
        with patch.object(backup, "MAX_MANIFEST_BYTES", 2):
            with self.assertRaisesRegex(backup.BackupError, "size limit"):
                backup.verify_backup(self.snapshot)

    def test_invalid_manifest_rejected(self):
        self.create()
        original = self.manifest()
        invalid_json = (
            b'{"format_version":1,"format_version":1}',
            b'{"invalid":NaN}', b"\xff", b"not json", b"[]",
        )
        for raw in invalid_json:
            with self.subTest(raw=raw):
                (self.snapshot / "manifest.json").write_bytes(raw)
                with self.assertRaises(backup.BackupError):
                    backup.verify_backup(self.snapshot)
        variants = [
            {"unexpected": "field"},
            {"format_version": True}, {"format_version": 2},
            {"created_at": 1}, {"created_at": "not a timestamp"},
            {"created_at": "2026-1-01T00:00:00Z"},
            {"records": []}, {"records": {"../secret": None}},
            {"records": {name: None for name in backup.RECORD_FILES}},
        ]
        for replacement in variants:
            with self.subTest(replacement=replacement):
                self.write_manifest({**original, **replacement})
                with self.assertRaises(backup.BackupError):
                    backup.verify_backup(self.snapshot)

    def test_invalid_manifest_record_metadata(self):
        self.create()
        name = "onboarding_history.csv"
        original = self.manifest()
        valid = original["records"][name]
        entries = [
            [], {"size": 1}, {**valid, "unexpected": 1},
            {**valid, "size": True}, {**valid, "size": -1},
            {**valid, "size": backup.MAX_RECORD_BYTES + 1},
            {**valid, "sha256": 1}, {**valid, "sha256": "G" * 64},
        ]
        for entry in entries:
            with self.subTest(entry=entry):
                records = {**original["records"], name: entry}
                self.write_manifest({**original, "records": records})
                with self.assertRaises(backup.BackupError):
                    backup.verify_backup(self.snapshot)

    def test_modified_record_rejected_before_staging(self):
        self.create()
        path = self.snapshot / "data/task_progress.json"
        path.write_bytes(b"[]\n")
        with self.assertRaisesRegex(backup.BackupError, "integrity"):
            backup.verify_backup(self.snapshot)
        with self.assertRaises(backup.BackupError):
            self.stage()
        self.assertFalse(self.recovery.exists())
        self.assert_live_unchanged()

    def test_missing_extra_and_case_changed_entries_rejected(self):
        self.create()
        for folder in (self.snapshot, self.snapshot / "data"):
            with self.subTest(folder=folder.name):
                extra = folder / "unlisted"
                extra.write_bytes(b"extra")
                with self.assertRaises(backup.BackupError):
                    backup.verify_backup(self.snapshot)
                extra.unlink()
        path = self.snapshot / "data/task_progress.json"
        path.unlink()
        with self.assertRaises(backup.BackupError):
            backup.verify_backup(self.snapshot)
        (self.snapshot / "data/TASK_PROGRESS.JSON").write_bytes(b"{}\n")
        with self.assertRaises(backup.BackupError):
            backup.verify_backup(self.snapshot)

    def test_required_file_missing_after_inventory_check(self):
        missing = self.root / "missing"
        with self.assertRaisesRegex(backup.BackupError, "required snapshot file"):
            backup._read_file(missing, 100)

    def test_write_failure_cleans_up_only_new_directory(self):
        with patch.object(backup, "_write_new_file", side_effect=OSError("failure")):
            with self.assertRaises(OSError):
                self.create()
        self.assertFalse(self.snapshot.exists())
        self.assert_live_unchanged()

    def test_failed_publish_verification_cleans_up_new_directory(self):
        with patch.object(backup, "_read_snapshot", side_effect=backup.BackupError("bad")):
            with self.assertRaises(backup.BackupError):
                self.create()
        self.assertFalse(self.snapshot.exists())
        self.assert_live_unchanged()

    def test_incomplete_write_rejected(self):
        stream = MagicMock()
        stream.write.return_value = 1
        with patch.object(Path, "open", return_value=contextlib.nullcontext(stream)):
            with self.assertRaisesRegex(OSError, "Incomplete"):
                backup._write_new_file(self.root / "new", b"longer")
        stream.flush.assert_not_called()

    def test_sync_failure_preserves_live_data(self):
        with patch.object(backup.os, "fsync", side_effect=OSError("sync failed")):
            with self.assertRaises(OSError):
                self.create()
        self.assertFalse(self.snapshot.exists())
        self.assert_live_unchanged()

    def test_hard_linked_source_and_backup_rejected(self):
        source = self.data / "task_progress.json"
        alias = self.root / "hardlink"
        try:
            os.link(source, alias)
        except OSError:
            self.skipTest("Hard links unavailable.")
        with self.assertRaises(OSError):
            self.create()
        alias.unlink()
        self.create()
        os.link(self.snapshot / "data/task_progress.json", alias)
        with self.assertRaises(OSError):
            backup.verify_backup(self.snapshot)

    def test_symbolic_link_source_and_backup_record_rejected(self):
        path = self.data / "task_progress.json"
        original = self.root / "original"
        path.rename(original)
        try:
            path.symlink_to(original)
        except (OSError, NotImplementedError):
            self.skipTest("File symbolic links unavailable.")
        with self.assertRaises(OSError):
            self.create()
        path.unlink()
        original.rename(path)
        self.create()
        record = self.snapshot / "data/task_progress.json"
        record.unlink()
        record.symlink_to(path)
        with self.assertRaises(OSError):
            backup.verify_backup(self.snapshot)

    def test_symbolic_link_directories_rejected(self):
        relocated = self.root / "relocated"
        self.data.rename(relocated)
        try:
            self.data.symlink_to(relocated, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symbolic links unavailable.")
        with self.assertRaises(backup.BackupError):
            self.create()
        self.data.unlink()
        relocated.rename(self.data)
        self.create()
        link = self.root / "snapshot-link"
        link.symlink_to(self.snapshot, target_is_directory=True)
        with self.assertRaises(backup.BackupError):
            backup.verify_backup(link)
        with self.assertRaises(backup.BackupError):
            backup.create_backup(self.live, link / "new")

    def test_windows_reparse_directory_metadata_rejected(self):
        metadata = SimpleNamespace(
            st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
        )
        with patch.object(Path, "lstat", return_value=metadata):
            with self.assertRaises(backup.BackupError):
                backup._ordinary_directory(self.root)

    def test_cli_create_verify_stage_and_errors(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(backup.main([
                "create", "--source", str(self.live), "--destination", str(self.snapshot),
            ]), 0)
            self.assertEqual(backup.main(["verify", "--backup", str(self.snapshot)]), 0)
            with patch.object(Path, "cwd", return_value=self.live):
                self.assertEqual(backup.main([
                    "stage", "--backup", str(self.snapshot),
                    "--destination", str(self.recovery),
                ]), 0)
            self.assertEqual(backup.main([
                "create", "--source", str(self.live), "--destination", str(self.snapshot),
            ]), 1)
            (self.snapshot / "data/task_progress.json").write_bytes(b"tampered")
            self.assertEqual(backup.main(["verify", "--backup", str(self.snapshot)]), 1)
        self.assertIn("Backup created and verified: 3", output.getvalue())
        self.assertIn("Backup verified: 3", output.getvalue())
        self.assertIn("Live records were NOT replaced.", output.getvalue())
        self.assertIn("integrity check failed", output.getvalue())
        self.assertNotIn(str(self.root), output.getvalue())
        self.assert_live_unchanged()

    def test_module_entrypoint_exit_status_and_no_writes(self):
        self.create()
        with (
            patch("sys.argv", [backup.__file__, "verify", "--backup", str(self.snapshot)]),
            contextlib.redirect_stdout(io.StringIO()),
            self.assertRaises(SystemExit) as raised,
        ):
            runpy.run_path(backup.__file__, run_name="__main__")
        self.assertEqual(raised.exception.code, 0)
        self.assertFalse(self.recovery.exists())
        self.assert_live_unchanged()


if __name__ == "__main__":
    unittest.main()
