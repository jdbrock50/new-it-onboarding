"""Validate local persistence using only fictional records and test-owned files."""

import csv
import json
import os
import stat
from contextlib import ExitStack
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from src import audit, checklist, history, local_storage, task_progress
from src.employee import Employee
from src.onboarding import OnboardingTask


class TestLocalPersistenceSecurity(TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(TemporaryDirectory()))
        self.data = self.root / "data"
        self.data.mkdir()
        self.output = self.root / "output"
        self.output.mkdir()
        for module, field, target in (
            (history, "HISTORY_FILE", self.data / "history.csv"),
            (audit, "AUDIT_FILE", self.data / "audit.jsonl"),
            (task_progress, "PROGRESS_FILE", self.data / "progress.json"),
            (checklist, "OUTPUT_DIR", self.output),
        ):
            self.stack.enter_context(patch.object(module, field, target))
        self.employee = Employee(
            first_name="Éléna", last_name="Example", job_title="Teacher",
            program="Sample", location="Test Campus", supervisor="Test Supervisor",
            start_date=date(2027, 1, 10), personal_email="test@example.org",
            device_needs=["Chromebook"],
        )
        self.task = OnboardingTask("Security", "Fictional requirement")

    def append_event(self, **kwargs):
        return audit.record_audit_event(
            "fictional_event", employee_email="test@example.org", **kwargs,
        )

    def save_history(self, identifier="record-1"):
        return history.save_onboarding_record(self.employee, onboarding_id=identifier)

    def set_progress(self, completed=True):
        return task_progress.set_task_completed("record-1", self.task, completed)

    def assert_no_temporary_files(self):
        self.assertEqual(list(self.root.rglob("*.tmp")), [])

    def test_missing_files_are_read_only(self):
        target = self.root / "missing" / "new.json"
        self.assertEqual(task_progress.load_task_progress(target), {})
        self.assertFalse(target.parent.exists())
        self.assertEqual(history.load_onboarding_history(), [])
        self.assertEqual(audit.load_audit_events(), [])
        self.assertEqual(list(self.data.iterdir()), [])

    def test_atomic_replace_uses_closed_synchronized_file(self):
        path = self.data / "atomic.bin"
        original_create = local_storage.tempfile.NamedTemporaryFile
        original_replace = local_storage.os.replace
        original_fsync = local_storage.os.fsync
        observed = []

        def create(*args, **kwargs):
            handle = original_create(*args, **kwargs)
            observed.append(handle)
            return handle

        def replace(source, destination):
            self.assertTrue(observed[-1].closed)
            self.assertEqual(Path(source).parent, path.parent)
            self.assertEqual(Path(source).read_bytes(), b"complete")
            sync.assert_called_once()
            return original_replace(source, destination)

        with (
            patch.object(local_storage.tempfile, "NamedTemporaryFile", side_effect=create),
            patch.object(local_storage.os, "fsync", wraps=original_fsync) as sync,
            patch.object(local_storage.os, "replace", side_effect=replace),
        ):
            local_storage.atomic_write_bytes(path, b"complete")
        self.assertEqual(path.read_bytes(), b"complete")
        self.assert_no_temporary_files()

    def test_fsync_failure_preserves_all_existing_stores(self):
        self.save_history()
        self.append_event()
        self.set_progress()
        checklist_path = checklist.create_checklist(
            self.employee, [self.task], onboarding_id="record-1",
        )
        for path, operation, exception in (
            (history.HISTORY_FILE, lambda: self.save_history("record-2"), OSError),
            (audit.AUDIT_FILE, self.append_event, audit.AuditWriteError),
            (task_progress.PROGRESS_FILE, lambda: self.set_progress(False), OSError),
            (checklist_path, lambda: checklist.create_checklist(
                self.employee, [], onboarding_id="record-1",
            ), OSError),
        ):
            with self.subTest(path=path.name):
                prior = path.read_bytes()
                with patch.object(os, "fsync", side_effect=OSError("Test failure")):
                    with self.assertRaises(exception):
                        operation()
                self.assertEqual(path.read_bytes(), prior)
                self.assert_no_temporary_files()

    def test_short_write_does_not_install_partial_file(self):
        path = self.data / "atomic.bin"
        path.write_bytes(b"original")
        real_create = local_storage.tempfile.NamedTemporaryFile

        def create(*args, **kwargs):
            handle = real_create(*args, **kwargs)
            write = handle.write

            def short_write(content):
                return write(content[:1])

            handle.write = short_write
            return handle

        with patch.object(local_storage.tempfile, "NamedTemporaryFile", side_effect=create):
            with self.assertRaisesRegex(OSError, "Incomplete storage write"):
                local_storage.atomic_write_bytes(path, b"replacement")
        self.assertEqual(path.read_bytes(), b"original")
        self.assert_no_temporary_files()

    def test_first_write_failure_does_not_create_final_file(self):
        path = self.data / "missing.bin"
        with patch.object(os, "replace", side_effect=OSError("Test failure")):
            with self.assertRaises(OSError):
                local_storage.atomic_write_bytes(path, b"content")
        self.assertFalse(path.exists())
        self.assert_no_temporary_files()

    def test_parent_and_destination_must_be_ordinary(self):
        parent = self.root / "not-directory"
        parent.write_bytes(b"protected")
        with self.assertRaisesRegex(OSError, "ordinary directory"):
            local_storage.atomic_write_bytes(parent / "file", b"x")
        self.assertEqual(parent.read_bytes(), b"protected")
        target = self.data / "directory"
        target.mkdir()
        with self.assertRaisesRegex(OSError, "ordinary file"):
            local_storage.regular_file_exists(target)
        self.assertTrue(target.is_dir())

    def test_reparse_metadata_is_rejected_on_any_test_platform(self):
        target = self.data / "fictional"
        real_lstat = Path.lstat
        for unsafe, mode in ((self.data, stat.S_IFDIR), (target, stat.S_IFREG)):
            with self.subTest(path=unsafe):
                def lstat(path, *args, **kwargs):
                    if path == unsafe:
                        return SimpleNamespace(
                            st_mode=mode, st_nlink=1,
                            st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
                        )
                    return real_lstat(path, *args, **kwargs)

                with patch.object(Path, "lstat", lstat):
                    with self.assertRaises(OSError):
                        local_storage.regular_file_exists(target)

    def test_hard_link_destinations_are_rejected_for_read_and_write(self):
        source = self.root / "protected.bin"
        source.write_bytes(b"protected")
        target = self.data / "linked"
        try:
            os.link(source, target)
        except (OSError, NotImplementedError):
            self.skipTest("Hard links unavailable.")
        for operation in (
            lambda: local_storage.regular_file_exists(target),
            lambda: local_storage.atomic_write_bytes(target, b"replacement"),
        ):
            with self.assertRaisesRegex(OSError, "hard links"):
                operation()
        self.assertEqual(source.read_bytes(), b"protected")
        self.assertEqual(target.read_bytes(), b"protected")

    def test_directory_symbolic_link_is_rejected_even_when_file_is_missing(self):
        target = self.root / "linked-data"
        try:
            target.symlink_to(self.data, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symbolic links unavailable.")
        with self.assertRaisesRegex(OSError, "ordinary directory"):
            local_storage.regular_file_exists(target / "new")
        with self.assertRaises(OSError):
            local_storage.atomic_write_bytes(target / "new", b"replacement")
        self.assertEqual(list(self.data.iterdir()), [])

    def test_dangling_symbolic_link_is_not_treated_as_missing(self):
        source = self.root / "missing.bin"
        try:
            audit.AUDIT_FILE.symlink_to(source)
        except (OSError, NotImplementedError):
            self.skipTest("File symbolic links unavailable.")
        with self.assertRaises(OSError):
            audit.load_audit_events()
        with self.assertRaises(audit.AuditWriteError):
            self.append_event()
        self.assertTrue(audit.AUDIT_FILE.is_symlink())
        self.assertFalse(source.exists())

    def test_all_three_store_boundaries_refuse_linked_files(self):
        source = self.root / "protected"
        source.write_bytes(b"protected")
        try:
            for path in (history.HISTORY_FILE, audit.AUDIT_FILE, task_progress.PROGRESS_FILE):
                os.link(source, path)
        except (OSError, NotImplementedError):
            self.skipTest("Hard links unavailable.")
        for operation, exception in (
            (history.load_onboarding_history, OSError),
            (self.save_history, OSError),
            (audit.load_audit_events, OSError),
            (self.append_event, audit.AuditWriteError),
            (task_progress.load_task_progress, OSError),
            (self.set_progress, OSError),
        ):
            with self.subTest(operation=operation):
                with self.assertRaises(exception):
                    operation()
        self.assertEqual(source.read_bytes(), b"protected")

    def test_audit_append_preserves_exact_previous_bytes_and_delimiter(self):
        prior = b'{"event_type":"existing"}\r\n\r\n{"event_type":"last"}'
        audit.AUDIT_FILE.write_bytes(prior)
        self.append_event(details={"unicode": "Español\u2028continued"})
        after = audit.AUDIT_FILE.read_bytes()
        self.assertTrue(after.startswith(prior + b"\n"))
        events = audit.load_audit_events()
        self.assertEqual([event["event_type"] for event in events],
                         ["existing", "last", "fictional_event"])
        self.assertEqual(events[-1]["details"]["unicode"], "Español\u2028continued")
        self.append_event()
        self.assertTrue(audit.AUDIT_FILE.read_bytes().startswith(after))
        self.assert_no_temporary_files()

    def test_ambiguous_or_damaged_audit_snapshot_cannot_be_extended(self):
        for invalid in (
            b'{"event_type":"ok"}\n{"details":{"a":1,"a":2}}\n',
            b'{"event_type":"ok"}\n{"count":NaN}\n',
            b'[]\n', b'{"unfinished":', b'\xff\n',
        ):
            with self.subTest(invalid=invalid):
                audit.AUDIT_FILE.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    audit.load_audit_events()
                with self.assertRaises(audit.AuditWriteError):
                    self.append_event()
                self.assertEqual(audit.AUDIT_FILE.read_bytes(), invalid)
        self.assert_no_temporary_files()

    def test_invalid_new_audit_details_leave_previous_events_untouched(self):
        self.append_event()
        prior = audit.AUDIT_FILE.read_bytes()
        for details in ([], {"count": float("nan")}, {"bad": object()}):
            with self.subTest(details=details):
                with self.assertRaises(audit.AuditWriteError):
                    self.append_event(details=details)
                self.assertEqual(audit.AUDIT_FILE.read_bytes(), prior)

    def test_bad_progress_entry_in_other_onboarding_blocks_all_updates(self):
        self.set_progress()
        data = task_progress.load_task_progress()
        for entry in ([], {"completed": "yes"}, {"completed": True, "updated_at": 1},
                      {"completed": True, "updated_at": "2027-01-01T00:00:00"}):
            with self.subTest(entry=entry):
                data["another-record"] = {"tasks": {"old-task": entry}}
                original = json.dumps(data).encode("utf-8")
                task_progress.PROGRESS_FILE.write_bytes(original)
                with self.assertRaises((ValueError, TypeError)):
                    task_progress.apply_task_progress("record-1", [self.task])
                self.assertFalse(self.task.completed)
                with self.assertRaises((ValueError, TypeError)):
                    self.set_progress(False)
                with self.assertRaises((ValueError, TypeError)):
                    task_progress.save_task_progress({})
                self.assertEqual(task_progress.PROGRESS_FILE.read_bytes(), original)

    def test_invalid_progress_input_never_creates_a_file(self):
        for data in (
            [], {1: {}}, {"": {}}, {"record": []}, {"record": {"tasks": []}},
            {"record": {"tasks": {"": {"completed": True}}}},
            {"record": {"tasks": {"a": None}}},
        ):
            with self.subTest(data=data):
                with self.assertRaises(TypeError):
                    task_progress.save_task_progress(data)
                self.assertFalse(task_progress.PROGRESS_FILE.exists())
        with self.assertRaises(ValueError):
            task_progress.set_task_completed(None, self.task, True)
        self.assert_no_temporary_files()

    def test_legacy_progress_without_timestamp_is_preserved(self):
        identifier = task_progress.task_id(self.task)
        data = {"record-1": {"tasks": {identifier: {"completed": True}}},
                "legacy": {"tasks": {"old-id": {"completed": False}}}}
        task_progress.save_task_progress(data)
        task_progress.apply_task_progress("record-1", [self.task])
        self.assertTrue(self.task.completed)
        self.set_progress(False)
        self.assertEqual(task_progress.load_task_progress()["legacy"], data["legacy"])

    def test_duplicate_json_keys_in_progress_are_rejected(self):
        path = task_progress.PROGRESS_FILE
        original = b'{"record-1":{"tasks":{"a":{"completed":true,"completed":false}}}}'
        path.write_bytes(original)
        with self.assertRaisesRegex(ValueError, "Duplicate JSON"):
            task_progress.load_task_progress()
        with self.assertRaises(ValueError):
            task_progress.save_task_progress({})
        self.assertEqual(path.read_bytes(), original)

    def write_legacy_history(self):
        with history.HISTORY_FILE.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["first_name", "created_at", "status"])
            writer.writeheader()
            writer.writerow({"first_name": "Legacy", "created_at": "2027-01-01",
                             "status": "Pending"})

    def test_history_migration_and_new_record_are_one_atomic_replacement(self):
        self.write_legacy_history()
        prior = history.HISTORY_FILE.read_bytes()
        with patch.object(os, "replace", side_effect=OSError):
            with self.assertRaises(OSError):
                self.save_history()
        self.assertEqual(history.HISTORY_FILE.read_bytes(), prior)
        real_replace = os.replace
        with patch.object(os, "replace", wraps=real_replace) as replace:
            self.save_history()
        replace.assert_called_once()
        rows = history.load_onboarding_history()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["first_name"], "Legacy")
        self.assertTrue(rows[0]["onboarding_id"])
        self.assertEqual(rows[0]["updated_at"], "2027-01-01")
        self.assertEqual(rows[1]["onboarding_id"], "record-1")
        self.assertEqual(rows[1]["first_name"], "Éléna")
        self.assert_no_temporary_files()

    def test_history_refuses_malformed_schema_or_rows_without_repair(self):
        for invalid in (
            b"", b"first_name,unknown\nA,B\n",
            b"first_name,first_name\nA,B\n", b"first_name,status\nA\n",
            b"first_name\nA,B\n", b'first_name\n"unclosed\n',
        ):
            with self.subTest(content=invalid):
                history.HISTORY_FILE.write_bytes(invalid)
                for operation in (history.load_onboarding_history,
                                  history.ensure_current_schema, self.save_history):
                    with self.assertRaises(ValueError):
                        operation()
                self.assertEqual(history.HISTORY_FILE.read_bytes(), invalid)
        self.assert_no_temporary_files()

    def test_duplicate_new_id_or_ambiguous_history_is_not_silently_repaired(self):
        self.save_history()
        existing = history.load_onboarding_history()[0]
        prior = history.HISTORY_FILE.read_bytes()
        for identifier in ("record-1", "", " record-2 ", "bad\nID"):
            with self.subTest(identifier=identifier):
                with self.assertRaises(ValueError):
                    self.save_history(identifier)
                self.assertEqual(history.HISTORY_FILE.read_bytes(), prior)
        history.write_onboarding_history([existing, dict(existing)])
        before = history.HISTORY_FILE.read_bytes()
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.save_history("record-2")
        self.assertEqual(history.HISTORY_FILE.read_bytes(), before)

    def test_generated_legacy_id_collision_is_rejected(self):
        history.write_onboarding_history([{"onboarding_id": "reserved"},
                                          {"onboarding_id": ""}])
        prior = history.HISTORY_FILE.read_bytes()
        with patch.object(history, "uuid4", return_value="reserved"):
            with self.assertRaisesRegex(ValueError, "Generated onboarding ID"):
                self.save_history()
        self.assertEqual(history.HISTORY_FILE.read_bytes(), prior)

    def test_writer_rejects_unknown_or_nontext_history_values(self):
        self.save_history()
        prior = history.HISTORY_FILE.read_bytes()
        for record in ([], {"unknown": "value"}, {"first_name": None}):
            with self.subTest(record=record):
                with self.assertRaises(ValueError):
                    history.write_onboarding_history([record])
                self.assertEqual(history.HISTORY_FILE.read_bytes(), prior)
