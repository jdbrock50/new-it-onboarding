"""Console workflow failure handling and read-only group recommendation tests."""

from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date
from io import StringIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from src import console
from src.group_approval import GroupApproval, GroupApprovalReview, GroupDecision
from src.group_catalog import GroupPolicy


ONBOARDING_ID = "TEST-WORKFLOW-001"
EMPLOYEE_EMAIL = "alex@example.org"
GROUP_EMAIL = "teachers@example.org"
ADMIN = "Test Administrator"


def make_record(**overrides):
    record = {
        "onboarding_id": ONBOARDING_ID,
        "first_name": "Alex",
        "middle_name": "",
        "last_name": "Morgan",
        "position": "Teacher",
        "department": "Education",
        "program": "Test Program",
        "location": "Test Campus",
        "supervisor": "Test Lead",
        "start_date": "2027-01-11",
        "personal_email": "alex.personal@example.org",
        "shore_email": EMPLOYEE_EMAIL,
        "devices": "",
        "status": "Pending",
        "additional_programs": "[]",
    }
    record.update(overrides)
    return record


def make_collected_employee():
    """A structural double for the already-tested employee input workflow."""
    return SimpleNamespace(
        first_name="Alex",
        middle_name="",
        last_name="Morgan",
        full_name="Alex Morgan",
        job_title="Teacher",
        department="Education",
        program="Test Program",
        additional_programs=[],
        location="Test Campus",
        supervisor="Test Lead",
        start_date=date(2027, 1, 11),
        personal_email="alex.personal@example.org",
        proposed_username="amorgan",
        device_needs=[],
    )


def make_review():
    """Use the actual local approval model with fictional groups."""
    return GroupApprovalReview(
        onboarding_id=ONBOARDING_ID,
        employee_email=EMPLOYEE_EMAIL,
        groups={
            GROUP_EMAIL: GroupApproval(
                group_email=GROUP_EMAIL,
                group_name="Teachers",
                policy=GroupPolicy.AUTOMATIC,
                reason="Teaching role",
            ),
            "staff@example.org": GroupApproval(
                group_email="staff@example.org",
                group_name="Staff",
                policy=GroupPolicy.IT_APPROVAL,
                reason="Staff access",
            ),
        },
    )


class TestConsoleWorkflowIntegrity(TestCase):
    """Test error paths with all read, write and external operations isolated."""

    def setUp(self):
        self.operations = {}
        for name in (
            "load_onboarding_history",
            "recommend_groups",
            "collect_employee_information",
            "_resolve_employee_email_with_details",
            "record_audit_event",
            "generate_onboarding_tasks",
            "apply_task_progress",
            "calculate_task_progress",
            "set_task_completed",
            "create_checklist",
            "save_onboarding_record",
            "update_onboarding_status",
            "restore_group_approval_review",
            "start_group_approval_review",
            "record_group_decision",
            "complete_group_approval_review",
            "reopen_group_approval_review",
            "build_overdue_alerts",
            "get_workspace_usernames",
            "get_workspace_group_usernames",
            "get_existing_usernames",
        ):
            patcher = patch.object(
                console,
                name,
                side_effect=AssertionError(f"Unexpected operation: {name}"),
            )
            self.operations[name] = patcher.start()
            self.addCleanup(patcher.stop)

    def operation(self, name):
        return self.operations[name]

    def allow(self, name, value=None):
        operation = self.operation(name)
        operation.side_effect = None
        operation.return_value = value
        return operation

    def fail(self, name, error):
        self.operation(name).side_effect = error

    def tearDown(self):
        for name in (
            "get_workspace_usernames",
            "get_workspace_group_usernames",
            "get_existing_usernames",
            "update_onboarding_status",
        ):
            self.operation(name).assert_not_called()

    def run_flow(self, function, answers=(), *args):
        """Capture a real console flow with finite input, including interrupts."""
        output = StringIO()
        responses = list(answers)
        with (
            patch("builtins.input", side_effect=responses) as mock_input,
            redirect_stdout(output),
        ):
            result = function(*args)

        self.assertIsNone(result)
        self.assertEqual(mock_input.call_count, len(responses))
        return output.getvalue()

    def allow_empty_recommendations(self):
        self.allow(
            "recommend_groups",
            SimpleNamespace(recommendations=(), review_notes=()),
        )

    def allow_history(self, record=None):
        if record is None:
            record = make_record()
        self.allow("load_onboarding_history", [record])
        return record

    def assert_no_checklist_write(self):
        self.operation("set_task_completed").assert_not_called()
        self.operation("create_checklist").assert_not_called()
        self.operation("save_onboarding_record").assert_not_called()

    def assert_no_group_write(self):
        for name in (
            "start_group_approval_review",
            "record_group_decision",
            "complete_group_approval_review",
            "reopen_group_approval_review",
            "record_audit_event",
        ):
            self.operation(name).assert_not_called()

    def test_group_recommendation_failure_prompts_manual_review(self):
        employee = make_collected_employee()
        for exception_type in (ValueError, TypeError, KeyError):
            with self.subTest(error=exception_type.__name__):
                self.operation("recommend_groups").reset_mock()
                self.fail("recommend_groups", exception_type("Fictional diagnostic"))

                output = self.run_flow(
                    console.display_group_recommendations, (), employee
                )

                self.operation("recommend_groups").assert_called_once_with(employee)
                self.assertIn(
                    f"Unable to calculate group recommendations ({exception_type.__name__}).",
                    output,
                )
                self.assertIn("Review group membership manually before granting access.", output)
                self.assertNotIn("Fictional diagnostic", output)
                self.assert_no_group_write()

    def test_empty_group_recommendations_display_manual_review_notice(self):
        employee = make_collected_employee()
        self.allow_empty_recommendations()

        output = self.run_flow(console.display_group_recommendations, (), employee)

        self.assertIn("No groups recommended. Review membership manually.", output)
        self.assertIn("Recommendations are advisory only.", output)
        self.assert_no_group_write()

    def test_group_recommendations_show_inheritance_parents_and_manual_notes(self):
        employee = make_collected_employee()
        groups = (
            SimpleNamespace(
                name="Teachers",
                email=GROUP_EMAIL,
                policy=GroupPolicy.AUTOMATIC,
                reason="Teaching role",
                inherited=False,
                parent_emails=(),
            ),
            SimpleNamespace(
                name="Staff",
                email="staff@example.org",
                policy=GroupPolicy.IT_APPROVAL,
                reason="Inherited access",
                inherited=True,
                parent_emails=(GROUP_EMAIL, "faculty@example.org"),
            ),
        )
        recommendations = SimpleNamespace(
            recommendations=groups,
            review_notes=("Verify access with supervisor.", "Review exceptions."),
        )
        before = deepcopy(recommendations)
        self.allow("recommend_groups", recommendations)

        output = self.run_flow(console.display_group_recommendations, (), employee)

        for line in (
            "- Teachers <teachers@example.org>",
            "  Policy: AUTOMATIC",
            "  Reason: Teaching role",
            "- Staff <staff@example.org>",
            "  Policy: INHERITED",
            "  Parent groups: teachers@example.org, faculty@example.org",
            "MANUAL REVIEW NOTES",
            "- Verify access with supervisor.",
            "- Review exceptions.",
            "Recommendations are advisory only. No group membership is changed.",
        ):
            self.assertIn(line, output.splitlines())
        self.assertEqual(recommendations, before)
        self.assert_no_group_write()

    def prepare_onboarding(self, *, verified):
        employee = make_collected_employee()
        self.allow("collect_employee_information", employee)
        self.allow(
            "_resolve_employee_email_with_details",
            (
                employee.proposed_username,
                EMPLOYEE_EMAIL,
                verified,
                {"users": "success", "groups": "success" if verified else "failed"},
            ),
        )
        self.allow_empty_recommendations()
        return employee

    def test_onboarding_without_devices_displays_none_and_allows_cancellation(self):
        self.prepare_onboarding(verified=True)
        self.allow("record_audit_event")

        output = self.run_flow(console.create_new_onboarding, ["n"])

        self.assertIn("Devices: None", output.splitlines())
        self.assertIn("Onboarding cancelled.", output)
        self.assert_no_checklist_write()
        names = [c.args[0] for c in self.operation("record_audit_event").call_args_list]
        self.assertEqual(names, ["verification_completed", "onboarding_cancelled"])

    def test_onboarding_audit_failure_stops_before_any_persistence(self):
        # Cover the uncovered denial and final-cancellation checkpoints as
        # well as other security-critical authorization checkpoints.
        cases = (
            (False, "override_declined", ["n"], ["verification_completed", "override_declined"]),
            (False, "onboarding_cancelled", ["n"],
             ["verification_completed", "override_declined", "onboarding_cancelled"]),
            (True, "onboarding_cancelled", ["n"],
             ["verification_completed", "onboarding_cancelled"]),
            (False, "override_approved", ["y", ADMIN, "Required for duties"],
             ["verification_completed", "override_approved"]),
            (True, "onboarding_creation_authorized", ["y"],
             ["verification_completed", "onboarding_creation_authorized"]),
        )
        for verified, broken_event, answers, expected in cases:
            with self.subTest(verified=verified, failed_event=broken_event):
                self.prepare_onboarding(verified=verified)
                audit = self.operation("record_audit_event")
                audit.reset_mock()

                def write_event(event_type, **kwargs):
                    if event_type == broken_event:
                        raise console.AuditWriteError("Fictional audit write failure")

                audit.side_effect = write_event
                output = self.run_flow(console.create_new_onboarding, answers)

                self.assertEqual([c.args[0] for c in audit.call_args_list], expected)
                self.assertIn(f"ERROR: {broken_event} audit could not be saved.", output)
                self.assertIn("Onboarding stopped because audit logging is unavailable.", output)
                self.assertNotIn("Onboarding created successfully.", output)
                self.operation("generate_onboarding_tasks").assert_not_called()
                self.assert_no_checklist_write()

    def test_checklist_history_read_errors_stop_without_prompt_or_write(self):
        for exception_type in (OSError, ValueError):
            with self.subTest(error=exception_type.__name__):
                self.fail("load_onboarding_history", exception_type("Fictional diagnostic"))

                output = self.run_flow(console.manage_onboarding_checklist)

                self.assertIn(
                    f"Unable to read onboarding history ({exception_type.__name__}).",
                    output,
                )
                self.operation("generate_onboarding_tasks").assert_not_called()
                self.operation("record_audit_event").assert_not_called()
                self.assert_no_checklist_write()

    def test_checklist_empty_history_stops_without_prompt_or_write(self):
        self.allow("load_onboarding_history", [])

        output = self.run_flow(console.manage_onboarding_checklist)

        self.assertIn("No onboarding records found.", output)
        self.operation("generate_onboarding_tasks").assert_not_called()
        self.operation("record_audit_event").assert_not_called()
        self.assert_no_checklist_write()

    def test_checklist_employee_selection_cancelled_without_write(self):
        self.allow_history()

        output = self.run_flow(console.manage_onboarding_checklist, ["C"])

        self.assertIn("Checklist management cancelled.", output)
        self.operation("generate_onboarding_tasks").assert_not_called()
        self.operation("record_audit_event").assert_not_called()
        self.assert_no_checklist_write()

    def test_checklist_record_without_id_is_rejected_before_task_loading(self):
        self.allow_history(make_record(onboarding_id="  "))

        output = self.run_flow(console.manage_onboarding_checklist, ["1"])

        self.assertIn("This record has no onboarding ID. No changes were made.", output)
        self.operation("generate_onboarding_tasks").assert_not_called()
        self.operation("record_audit_event").assert_not_called()
        self.assert_no_checklist_write()

    def prepare_checklist(self):
        self.allow_history()
        task = SimpleNamespace(
            category="Security",
            description="Verify MFA",
            completed=False,
        )
        tasks = [task]
        self.allow("generate_onboarding_tasks", tasks)
        self.allow("apply_task_progress")

        def progress(items):
            completed = sum(item.completed for item in items)
            return {
                "total": len(items),
                "completed": completed,
                "percentage": 100 * completed,
            }

        self.operation("calculate_task_progress").side_effect = progress
        return task, tasks

    def test_checklist_load_failure_reports_error_without_state_change(self):
        for exception_type in (KeyError, ValueError, TypeError, OSError):
            with self.subTest(error=exception_type.__name__):
                task, tasks = self.prepare_checklist()
                self.operation("apply_task_progress").reset_mock()
                self.fail("apply_task_progress", exception_type("Fictional failure"))

                output = self.run_flow(console.manage_onboarding_checklist, ["1"])

                self.operation("apply_task_progress").assert_called_once_with(
                    ONBOARDING_ID, tasks
                )
                self.assertIn(
                    f"Unable to load checklist ({exception_type.__name__}).", output
                )
                self.assertFalse(task.completed)
                self.operation("calculate_task_progress").assert_not_called()
                self.operation("record_audit_event").assert_not_called()
                self.assert_no_checklist_write()

    def test_checklist_save_failure_keeps_task_unchanged_after_authorization(self):
        for exception_type in (OSError, ValueError, TypeError):
            with self.subTest(error=exception_type.__name__):
                task, _ = self.prepare_checklist()
                audit = self.allow("record_audit_event")
                audit.reset_mock()
                save = self.operation("set_task_completed")
                save.reset_mock()
                self.fail("set_task_completed", exception_type("Fictional failure"))

                output = self.run_flow(
                    console.manage_onboarding_checklist, ["1", "1", "yes"]
                )

                save.assert_called_once_with(ONBOARDING_ID, task, True)
                self.assertEqual(audit.call_count, 2)
                authorized, failed = audit.call_args_list
                self.assertEqual(authorized.args, ("task_progress_change_authorized",))
                self.assertEqual(authorized.kwargs["employee_email"], EMPLOYEE_EMAIL)
                details = authorized.kwargs["details"]
                self.assertEqual(
                    details,
                    {
                        "change_id": details["change_id"],
                        "onboarding_id": ONBOARDING_ID,
                        "task_category": "Security",
                        "task_description": "Verify MFA",
                        "previous_completed": False,
                        "requested_completed": True,
                    },
                )
                self.assertEqual(failed.args, ("task_progress_change_failed",))
                self.assertEqual(
                    failed.kwargs["details"],
                    {**details, "error_type": exception_type.__name__},
                )
                self.assertIn(
                    f"Unable to save task progress ({exception_type.__name__}).", output
                )
                self.assertIn("The authorization was audited. Verify stored progress before retrying.", output)
                self.assertNotIn("Task marked complete.", output)
                self.assertFalse(task.completed)
                self.operation("create_checklist").assert_not_called()

    def test_checklist_text_regeneration_failure_preserves_saved_progress(self):
        for exception_type in (OSError, ValueError):
            with self.subTest(error=exception_type.__name__):
                task, tasks = self.prepare_checklist()
                self.allow("record_audit_event").reset_mock()
                self.allow("set_task_completed").reset_mock()
                self.operation("create_checklist").reset_mock()
                self.fail("create_checklist", exception_type("Fictional failure"))

                output = self.run_flow(
                    console.manage_onboarding_checklist, ["1", "1", "yes", "C"]
                )

                self.operation("set_task_completed").assert_called_once_with(
                    ONBOARDING_ID, task, True
                )
                self.assertEqual(self.operation("record_audit_event").call_count, 2)
                self.operation("create_checklist").assert_called_once()
                self.assertEqual(
                    self.operation("create_checklist").call_args.args[1], tasks
                )
                self.assertEqual(
                    self.operation("create_checklist").call_args.kwargs,
                    {"shore_email": EMPLOYEE_EMAIL, "onboarding_id": ONBOARDING_ID},
                )
                self.assertTrue(task.completed)
                self.assertIn("Task marked complete.", output)
                self.assertIn(
                    f"WARNING: Text checklist could not be updated ({exception_type.__name__}).",
                    output,
                )
                self.assertIn("Progress was saved. Reopen this menu to retry later.", output)
                self.assertNotIn("Updated checklist:", output)
                self.assertIn("Progress: 1/1 (100%)", output)

    def test_group_review_history_read_errors_do_not_start_or_restore_review(self):
        for exception_type in (OSError, ValueError, TypeError):
            with self.subTest(error=exception_type.__name__):
                self.fail("load_onboarding_history", exception_type("Fictional failure"))

                output = self.run_flow(console.review_group_recommendations)

                self.assertIn(
                    f"Unable to read onboarding history ({exception_type.__name__}).",
                    output,
                )
                self.operation("restore_group_approval_review").assert_not_called()
                self.assert_no_group_write()

    def test_group_review_rejects_malformed_employee_record(self):
        cases = (
            ({"start_date": "2027-02-30"}, ValueError),
            ({"start_date": None}, TypeError),
            ({"personal_email": None}, KeyError),
        )
        for overrides, exception_type in cases:
            with self.subTest(error=exception_type.__name__):
                record = make_record(**overrides)
                if exception_type is KeyError:
                    del record["personal_email"]
                self.allow_history(record)

                output = self.run_flow(console.review_group_recommendations, ["1"])

                self.assertIn(
                    f"Unable to load employee information ({exception_type.__name__}).",
                    output,
                )
                self.assertIn("No approvals were recorded and no group memberships were changed.", output)
                self.operation("recommend_groups").assert_not_called()
                self.operation("restore_group_approval_review").assert_not_called()
                self.assert_no_group_write()

    def test_group_review_restore_failure_does_not_fall_back_to_new_review(self):
        self.allow_history()
        self.allow_empty_recommendations()
        for exception_type in (OSError, ValueError, TypeError):
            with self.subTest(error=exception_type.__name__):
                restore = self.operation("restore_group_approval_review")
                restore.reset_mock()
                self.fail("restore_group_approval_review", exception_type("Fictional failure"))

                output = self.run_flow(console.review_group_recommendations, ["1"])

                restore.assert_called_once_with(onboarding_id=ONBOARDING_ID)
                self.assertIn(
                    f"Unable to restore group approval review ({exception_type.__name__}).",
                    output,
                )
                self.assertNotIn("Start a new local group approval review", output)
                self.assert_no_group_write()

    def prepare_existing_review(self):
        self.allow_history()
        self.allow_empty_recommendations()
        review = make_review()
        self.allow("restore_group_approval_review", review)
        return review

    def test_group_review_interrupted_administrator_prompt_prevents_decision_save(self):
        for exception_type in (EOFError, KeyboardInterrupt, OSError):
            with self.subTest(error=exception_type.__name__):
                review = self.prepare_existing_review()
                before = deepcopy(review)

                output = self.run_flow(
                    console.review_group_recommendations,
                    ["1", "y", "1", "1", "y", exception_type()],
                )

                self.assertIn("Administrator name is required. No decision was saved.", output)
                self.assertEqual(review, before)
                self.assert_no_group_write()

    def test_group_review_unavailable_selected_group_prevents_decision_save(self):
        review = self.prepare_existing_review()
        before = deepcopy(review)

        # Simulate a stale selection from a list that no longer contains the
        # chosen group; the console must not delegate a decision write.
        with patch.object(
            console, "select_group_for_review", return_value="missing@example.org"
        ) as selector:
            output = self.run_flow(
                console.review_group_recommendations,
                ["1", "y", "1", "y", ADMIN],
            )

        selector.assert_called_once_with(review)
        self.assertIn("Selected group is unavailable. No decision was saved.", output)
        self.assertEqual(review, before)
        self.assert_no_group_write()

    def test_group_review_interrupted_change_reason_prevents_decision_save(self):
        for exception_type in (EOFError, KeyboardInterrupt, OSError):
            with self.subTest(error=exception_type.__name__):
                review = self.prepare_existing_review()
                review.groups[GROUP_EMAIL].decision = GroupDecision.APPROVED
                before = deepcopy(review)

                output = self.run_flow(
                    console.review_group_recommendations,
                    ["1", "y", "1", "2", "y", ADMIN, exception_type()],
                )

                self.assertIn("A change reason is required. No decision was saved.", output)
                self.assertEqual(review, before)
                self.assert_no_group_write()

    def test_overdue_alerts_display_upcoming_and_due_today_with_correct_dates(self):
        record = self.allow_history()
        base_alert = {
            "employee": "Alex Morgan",
            "priority": "Medium",
            "start_date": "2027-01-11",
            "shore_email": EMPLOYEE_EMAIL,
            "status": "Pending",
            "program": "",
            "location": "",
            "remaining": 2,
            "completed": 1,
            "total": 3,
            "percentage": 33,
        }
        report = {
            "as_of": "2027-01-08",
            "upcoming_days": 7,
            "counts": {"Overdue": 0, "Due Today": 1, "Upcoming": 1},
            "total_alerts": 2,
            "priority_counts": {"Critical": 0, "High": 0, "Medium": 2, "Low": 0},
            "alerts": [
                {**base_alert, "alert": "Upcoming", "days_until_start": 3},
                {**base_alert, "alert": "Due Today", "start_date": "2027-01-08"},
            ],
            "errors": [],
        }
        before = deepcopy(report)
        self.allow("build_overdue_alerts", report)

        output = self.run_flow(
            console.view_overdue_onboarding_alerts, ["", "", ""]
        )

        self.operation("build_overdue_alerts").assert_called_once_with(
            [record], program=None, location=None, priority=None
        )
        self.assertIn("1. Alex Morgan — Upcoming", output)
        self.assertIn("2. Alex Morgan — Due Today", output)
        self.assertEqual(output.count("Days Until Start: 3"), 1)
        self.assertNotIn("Days Overdue:", output)
        self.assertEqual(output.count("Program: Not specified"), 2)
        self.assertEqual(output.count("Location: Not specified"), 2)
        self.assertEqual(report, before)
        self.assert_no_checklist_write()
        self.assert_no_group_write()
