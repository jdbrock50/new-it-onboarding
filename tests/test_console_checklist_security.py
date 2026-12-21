"""Exercise stable checklist identity using real local records and task progress."""

from contextlib import ExitStack, redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID

from src import audit, checklist, console, history, task_progress
from src.employee import Employee


class TestConsoleChecklistSecurity(TestCase):
    """Use real local storage only inside a test-owned temporary directory."""

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(TemporaryDirectory()))
        data = root / "data"
        self.output_dir = root / "output"
        stack.enter_context(patch.object(checklist, "OUTPUT_DIR", self.output_dir))
        stack.enter_context(patch.object(history, "DATA_DIR", data))
        stack.enter_context(
            patch.object(history, "HISTORY_FILE", data / "onboarding_history.csv")
        )
        stack.enter_context(patch.object(audit, "DATA_DIR", data))
        stack.enter_context(
            patch.object(audit, "AUDIT_FILE", data / "onboarding_audit.jsonl")
        )
        stack.enter_context(
            patch.object(task_progress, "PROGRESS_FILE", data / "task_progress.json")
        )
        stack.enter_context(
            patch.object(console, "get_workspace_usernames", return_value=set())
        )
        stack.enter_context(
            patch.object(console, "get_workspace_group_usernames", return_value=set())
        )
        stack.enter_context(patch.object(console, "display_group_recommendations"))
        self.output = stack.enter_context(redirect_stdout(StringIO()))
        self.employee = Employee(
            first_name="Avery",
            last_name="Example",
            job_title="Teacher",
            program="Fictional Program",
            location="Test Campus",
            supervisor="Example Supervisor",
            start_date=date(2027, 1, 11),
            personal_email="avery@example.org",
            device_needs=["Chromebook"],
        )

    def create_onboarding(self):
        with (
            patch.object(
                console, "collect_employee_information", return_value=self.employee
            ),
            patch("builtins.input", return_value="yes"),
        ):
            console.create_new_onboarding()

    def test_creation_links_files_to_distinct_persisted_ids_and_regeneration(self):
        self.create_onboarding()
        self.create_onboarding()
        first, second = history.load_onboarding_history()
        first_id, second_id = first["onboarding_id"], second["onboarding_id"]
        self.assertEqual(UUID(first_id).version, 4)
        self.assertEqual(UUID(second_id).version, 4)
        self.assertNotEqual(first_id, second_id)

        first_path = self.output_dir / checklist.checklist_filename(first_id)
        second_path = self.output_dir / checklist.checklist_filename(second_id)
        first_bytes = first_path.read_bytes()
        second_before = second_path.read_text(encoding="utf-8")
        self.assertIn("Employee: Avery Example", second_before)
        self.assertIn(f"Shore Email: {second['shore_email']}", second_before)
        self.assertNotEqual(first["shore_email"], second["shore_email"])
        self.assertEqual(set(self.output_dir.iterdir()), {first_path, second_path})

        # Select the second record and complete its first task.
        with patch("builtins.input", side_effect=["2", "1", "yes", "C"]):
            console.manage_onboarding_checklist()

        second_after = second_path.read_text(encoding="utf-8")
        self.assertIn("[X] Verify proposed Shore username", second_after)
        self.assertNotEqual(second_before, second_after)
        self.assertEqual(first_path.read_bytes(), first_bytes)
        self.assertEqual(set(self.output_dir.iterdir()), {first_path, second_path})

        progress = task_progress.load_task_progress()
        self.assertEqual(set(progress), {second_id})
        self.assertIn(f"Updated checklist: {second_path}", self.output.getvalue())

        events = audit.load_audit_events()
        created = [event for event in events if event["event_type"] == "onboarding_created"]
        self.assertEqual(
            [event["details"]["checklist_path"] for event in created],
            [str(first_path), str(second_path)],
        )

    def test_denied_creation_does_not_generate_identifier_or_write_checklist(self):
        with (
            patch.object(
                console, "collect_employee_information", return_value=self.employee
            ),
            patch("builtins.input", return_value="no"),
            patch.object(console, "uuid4") as uuid,
        ):
            console.create_new_onboarding()

        uuid.assert_not_called()
        self.assertFalse(self.output_dir.exists())
        self.assertFalse(history.HISTORY_FILE.exists())
