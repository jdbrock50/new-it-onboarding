"""Direct tests for checklist creation using fictional employee/task records."""

from datetime import date
from hashlib import sha256
import os
import stat
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from src import checklist


ONBOARDING_ID = "fictional-onboarding-001"
EXPECTED_FILENAME = f"onboarding_{sha256(ONBOARDING_ID.encode()).hexdigest()}.txt"


# Keep the expected category order independent of the production constant so
# an accidental change in that order is detected by the tests.
EXPECTED_CATEGORIES = (
    "Accounts & Access",
    "Device",
    "Network",
    "Printing",
    "Software",
    "Security",
    "Needs Review",
    "Final Verification",
    "Employee Handoff",
)


def make_employee(**overrides):
    """Supply the employee attributes consumed by the checklist generator.

    These structural test doubles deliberately isolate file generation from
    username generation and other Employee business logic.
    """
    fields = {
        "first_name": "Alex",
        "last_name": "Morgan",
        "full_name": "Alex Morgan",
        "job_title": "Teacher",
        "program": "Fictional Learning Program",
        "location": "Test Campus",
        "supervisor": "Taylor Example",
        "start_date": date(2027, 1, 11),
        "personal_email": "alex.personal@example.org",
        "proposed_shore_email": "amorgan@example.org",
        "device_needs": ["Chromebook", "iPad"],
    }
    fields.update(overrides)
    return SimpleNamespace(**fields)


def make_task(category, description, completed=False):
    """Supply the task attributes consumed by checklist rendering."""
    return SimpleNamespace(
        category=category,
        description=description,
        completed=completed,
    )


class TestChecklistGeneration(TestCase):
    """Generate actual text files, but only in a test-owned directory."""

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.output_dir = Path(temporary.name) / "output"

        directory_patch = patch.object(
            checklist, "OUTPUT_DIR", self.output_dir
        )
        directory_patch.start()
        self.addCleanup(directory_patch.stop)

        self.employee = make_employee()

    def create(self, tasks=None, **kwargs):
        """Invoke the real generator and return its path and decoded text."""
        if tasks is None:
            tasks = []
        kwargs.setdefault("onboarding_id", ONBOARDING_ID)
        path = checklist.create_checklist(self.employee, tasks, **kwargs)
        self.assertIsInstance(path, Path)
        self.assertTrue(path.is_file())
        return path, path.read_text(encoding="utf-8")

    def test_creates_output_directory_and_returns_expected_path(self):
        self.assertFalse(self.output_dir.exists())

        path, _ = self.create()

        self.assertTrue(self.output_dir.is_dir())
        self.assertEqual(path, self.output_dir / EXPECTED_FILENAME)
        self.assertEqual(list(self.output_dir.iterdir()), [path])

    def test_existing_output_directory_is_supported(self):
        self.output_dir.mkdir()
        unrelated_file = self.output_dir / "unrelated.txt"
        unrelated_file.write_text("Do not change", encoding="utf-8")

        path, _ = self.create()

        self.assertTrue(path.is_file())
        self.assertEqual(
            unrelated_file.read_text(encoding="utf-8"), "Do not change"
        )

    def test_complete_employee_metadata_and_header(self):
        _, text = self.create()

        self.assertEqual(
            text.splitlines(),
            [
                "SHORE EDUCATIONAL COLLABORATIVE",
                "NEW EMPLOYEE IT ONBOARDING",
                "=" * 40,
                "",
                "Employee: Alex Morgan",
                "Position: Teacher",
                "Program/Department: Fictional Learning Program",
                "Location: Test Campus",
                "Supervisor: Taylor Example",
                "Start Date: 2027-01-11",
                "Personal Email: alex.personal@example.org",
                "Shore Email: amorgan@example.org",
                "Device Needs: Chromebook, iPad",
            ],
        )

    def test_resolved_email_takes_precedence_over_proposed_email(self):
        _, text = self.create(shore_email="amorgan2@example.org")

        self.assertIn("Shore Email: amorgan2@example.org", text.splitlines())
        self.assertNotIn("Shore Email: amorgan@example.org", text.splitlines())

    def test_omitted_none_and_empty_email_use_proposed_email(self):
        for kwargs in ({}, {"shore_email": None}, {"shore_email": ""}):
            with self.subTest(kwargs=kwargs):
                _, text = self.create(**kwargs)
                self.assertIn("Shore Email: amorgan@example.org", text.splitlines())

    def test_empty_device_needs_uses_none_placeholder(self):
        self.employee.device_needs = []

        _, text = self.create()

        self.assertIn("Device Needs: None", text.splitlines())

    def test_single_device_does_not_include_extra_separator(self):
        self.employee.device_needs = ["Windows"]

        _, text = self.create()

        self.assertIn("Device Needs: Windows", text.splitlines())

    def test_categories_render_in_defined_order_regardless_of_task_order(self):
        # Provide all categories in reverse order to verify ordering is
        # controlled by the checklist, not by input order.
        tasks = [
            make_task(category, f"Task for {category}")
            for category in reversed(EXPECTED_CATEGORIES)
        ]

        _, text = self.create(tasks)

        lines = text.splitlines()
        headings = [
            line for line in lines
            if line in {category.upper() for category in EXPECTED_CATEGORIES}
        ]
        self.assertEqual(
            headings, [category.upper() for category in EXPECTED_CATEGORIES]
        )
        for category in EXPECTED_CATEGORIES:
            index = lines.index(category.upper())
            self.assertEqual(lines[index + 1], "-" * len(category))
            self.assertEqual(lines[index + 2], f"[ ] Task for {category}")

    def test_task_order_is_preserved_within_each_category(self):
        tasks = [
            make_task("Security", "Enable MFA"),
            make_task("Device", "Prepare laptop"),
            make_task("Security", "Verify recovery options", completed=True),
            make_task("Security", "Confirm access policy"),
        ]

        _, text = self.create(tasks)

        lines = text.splitlines()
        security_index = lines.index("SECURITY")
        self.assertEqual(
            lines[security_index + 2:security_index + 5],
            [
                "[ ] Enable MFA",
                "[X] Verify recovery options",
                "[ ] Confirm access policy",
            ],
        )
        self.assertLess(lines.index("DEVICE"), security_index)

    def test_empty_categories_are_not_rendered(self):
        tasks = [make_task("Printing", "Configure printer")]

        _, text = self.create(tasks)

        lines = text.splitlines()
        self.assertIn("PRINTING", lines)
        self.assertIn("[ ] Configure printer", lines)
        for category in EXPECTED_CATEGORIES:
            if category != "Printing":
                self.assertNotIn(category.upper(), lines)

    def test_empty_task_list_contains_metadata_only(self):
        _, text = self.create([])

        lines = text.splitlines()
        self.assertIn("Employee: Alex Morgan", lines)
        self.assertFalse(any(line.startswith(("[X]", "[ ]")) for line in lines))
        for category in EXPECTED_CATEGORIES:
            self.assertNotIn(category.upper(), lines)

    def test_completed_and_pending_tasks_have_distinct_checkboxes(self):
        tasks = [
            make_task("Device", "Enroll Chromebook", completed=True),
            make_task("Device", "Install updates", completed=False),
        ]

        _, text = self.create(tasks)

        self.assertIn("[X] Enroll Chromebook", text.splitlines())
        self.assertIn("[ ] Install updates", text.splitlines())
        self.assertNotIn("[ ] Enroll Chromebook", text.splitlines())
        self.assertNotIn("[X] Install updates", text.splitlines())
        self.assertTrue(tasks[0].completed)
        self.assertFalse(tasks[1].completed)

    def test_unicode_names_and_descriptions_are_written_as_utf8(self):
        self.employee = make_employee(
            first_name="José",
            last_name="Muñoz",
            full_name="José Muñoz",
            program="Educación",
        )

        path, text = self.create(
            [make_task("Employee Handoff", "Entregar información al empleado")]
        )

        self.assertEqual(path.name, EXPECTED_FILENAME)
        self.assertIn("Employee: José Muñoz", text.splitlines())
        self.assertIn("Program/Department: Educación", text.splitlines())
        self.assertIn(
            "[ ] Entregar información al empleado", text.splitlines()
        )
        self.assertIn("José Muñoz".encode("utf-8"), path.read_bytes())

    def test_regenerating_same_employee_checklist_updates_task_progress(self):
        tasks = [make_task("Security", "Enable MFA")]

        original_path, original_text = self.create(tasks)
        self.assertIn("[ ] Enable MFA", original_text.splitlines())

        tasks[0].completed = True
        updated_path, updated_text = self.create(tasks)

        self.assertEqual(updated_path, original_path)
        self.assertIn("[X] Enable MFA", updated_text.splitlines())
        self.assertNotIn("[ ] Enable MFA", updated_text.splitlines())
        self.assertEqual(list(self.output_dir.iterdir()), [original_path])

    def test_output_directory_failure_propagates(self):
        # Portable failure: the expected directory is a normal file.
        self.output_dir.write_text("Not a directory", encoding="utf-8")

        with self.assertRaises(OSError):
            checklist.create_checklist(self.employee, [], onboarding_id=ONBOARDING_ID)

        self.assertEqual(
            self.output_dir.read_text(encoding="utf-8"), "Not a directory"
        )

    def test_output_file_write_failure_propagates(self):
        # The reserved destination is a directory, so writing to it must fail.
        self.output_dir.mkdir()
        destination = self.output_dir / EXPECTED_FILENAME
        destination.mkdir()

        with self.assertRaises(OSError):
            checklist.create_checklist(self.employee, [], onboarding_id=ONBOARDING_ID)

        self.assertTrue(destination.is_dir())
        self.assertEqual(list(destination.iterdir()), [])

    def test_invalid_id_rejected_before_output_creation(self):
        for onboarding_id in ("", "  ", None, 42):
            with self.subTest(onboarding_id=onboarding_id):
                with self.assertRaises(ValueError):
                    checklist.create_checklist(
                        self.employee, [], onboarding_id=onboarding_id
                    )
                self.assertFalse(self.output_dir.exists())

    def test_path_like_names_and_legacy_identifiers_remain_contained(self):
        for name in ("../outside", r"C:\outside", "CON", "NUL", "x" * 300):
            with self.subTest(name=name):
                self.employee.first_name = name
                self.employee.last_name = name
                self.employee.full_name = f"{name} Example"
                path, text = self.create(onboarding_id=name)
                self.assertEqual(path.parent, self.output_dir)
                self.assertRegex(path.name, r"^onboarding_[0-9a-f]{64}\.txt$")
                self.assertEqual(path.resolve().parent, self.output_dir.resolve())
                self.assertIn(f"Employee: {name} Example", text)

    def test_distinct_ids_keep_same_name_checklists_separate(self):
        first, original = self.create(
            [make_task("Device", "First task")], onboarding_id="record-1"
        )
        second, second_text = self.create(
            [make_task("Device", "Second task")], onboarding_id="record-2"
        )
        self.assertNotEqual(first, second)
        self.assertEqual(first.read_text(encoding="utf-8"), original)
        self.assertIn("Second task", second_text)

    def test_changed_employee_name_does_not_change_record_path(self):
        first, _ = self.create()
        self.employee = make_employee(
            first_name="Avery", last_name="Example", full_name="Avery Example"
        )
        second, updated = self.create(onboarding_id=f" {ONBOARDING_ID} ")
        self.assertEqual(first, second)
        self.assertIn("Employee: Avery Example", updated)

    def test_legacy_name_based_file_is_not_overwritten(self):
        self.output_dir.mkdir()
        legacy = self.output_dir / "morgan_alex_onboarding.txt"
        legacy.write_text("Existing checklist", encoding="utf-8")
        path, _ = self.create()
        self.assertNotEqual(path, legacy)
        self.assertEqual(legacy.read_text(encoding="utf-8"), "Existing checklist")

    def test_symlinked_output_directory_is_rejected(self):
        outside = self.output_dir.parent / "outside"
        outside.mkdir()
        try:
            self.output_dir.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symbolic links unavailable.")
        with self.assertRaises(OSError):
            self.create()
        self.assertEqual(list(outside.iterdir()), [])

    def test_symlinked_destination_is_rejected_without_changing_target(self):
        self.output_dir.mkdir()
        outside = self.output_dir.parent / "outside.txt"
        outside.write_text("Protected", encoding="utf-8")
        destination = self.output_dir / EXPECTED_FILENAME
        try:
            destination.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("File symbolic links unavailable.")
        with self.assertRaises(OSError):
            self.create()
        self.assertTrue(destination.is_symlink())
        self.assertEqual(outside.read_text(encoding="utf-8"), "Protected")

    def test_hard_linked_destination_is_rejected(self):
        self.output_dir.mkdir()
        outside = self.output_dir.parent / "outside.txt"
        outside.write_text("Protected", encoding="utf-8")
        destination = self.output_dir / EXPECTED_FILENAME
        try:
            os.link(outside, destination)
        except (OSError, NotImplementedError):
            self.skipTest("Hard links unavailable.")
        with self.assertRaises(OSError):
            self.create()
        self.assertEqual(destination.read_text(encoding="utf-8"), "Protected")
        self.assertEqual(outside.read_text(encoding="utf-8"), "Protected")

    def test_reparse_metadata_rejected_even_if_mode_is_regular(self):
        metadata = SimpleNamespace(
            st_mode=stat.S_IFREG,
            st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
            st_nlink=1,
        )
        with patch.object(Path, "lstat", return_value=metadata):
            with self.assertRaises(OSError):
                checklist._validate_destination(Path("fictional.txt"))

    def test_replace_failure_preserves_existing_checklist(self):
        path, original = self.create()
        with patch.object(checklist.os, "replace", side_effect=OSError("Failure")):
            with self.assertRaises(OSError):
                self.create([make_task("Security", "New task")])
        self.assertEqual(path.read_text(encoding="utf-8"), original)
        self.assertEqual(list(self.output_dir.iterdir()), [path])

    def test_temp_creation_failure_leaves_no_partial_output(self):
        with patch.object(
            checklist, "NamedTemporaryFile", side_effect=OSError("Failure")
        ):
            with self.assertRaises(OSError):
                self.create()
        self.assertEqual(list(self.output_dir.iterdir()), [])

    def test_output_directory_reparse_metadata_is_rejected(self):
        self.output_dir.mkdir()
        metadata = SimpleNamespace(
            st_mode=stat.S_IFDIR,
            st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
        )
        with patch.object(Path, "lstat", return_value=metadata):
            with self.assertRaises(OSError):
                self.create()
        self.assertEqual(list(self.output_dir.iterdir()), [])

    def test_encoding_failure_preserves_existing_checklist(self):
        path, original = self.create()
        self.employee.full_name = "Invalid unicode \ud800"
        with self.assertRaises(UnicodeError):
            self.create()
        self.assertEqual(path.read_text(encoding="utf-8"), original)
        self.assertEqual(list(self.output_dir.iterdir()), [path])
