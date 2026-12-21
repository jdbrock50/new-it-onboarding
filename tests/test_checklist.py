"""Direct tests for checklist creation using fictional employee/task records."""

from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from src import checklist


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
        path = checklist.create_checklist(self.employee, tasks, **kwargs)
        self.assertIsInstance(path, Path)
        self.assertTrue(path.is_file())
        return path, path.read_text(encoding="utf-8")

    def test_creates_output_directory_and_returns_expected_path(self):
        self.assertFalse(self.output_dir.exists())

        path, _ = self.create()

        self.assertTrue(self.output_dir.is_dir())
        self.assertEqual(path, self.output_dir / "morgan_alex_onboarding.txt")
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

        self.assertEqual(path.name, "muñoz_josé_onboarding.txt")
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
            checklist.create_checklist(self.employee, [])

        self.assertEqual(
            self.output_dir.read_text(encoding="utf-8"), "Not a directory"
        )

    def test_output_file_write_failure_propagates(self):
        # The reserved destination is a directory, so writing to it must fail.
        self.output_dir.mkdir()
        destination = self.output_dir / "morgan_alex_onboarding.txt"
        destination.mkdir()

        with self.assertRaises(OSError):
            checklist.create_checklist(self.employee, [])

        self.assertTrue(destination.is_dir())
        self.assertEqual(list(destination.iterdir()), [])
