"""Conservative group policy and malformed audit reporting regression tests."""

import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src import audit, group_catalog
from src.employee import Employee
from src.group_approval import GroupApprovalError, start_group_approval_review
from src.group_approval_reporting import generate_group_approval_report
from src.group_catalog import (
    DOMAIN,
    GroupDefinition,
    GroupPolicy,
    get_group,
    get_group_policy,
    inherited_parent_emails,
)
from src.group_recommendations import (
    GroupRecommendation,
    GroupRecommendationResult,
    recommend_groups,
)


def address(local_part):
    return f"{local_part}@{DOMAIN}"


def make_group(local_part, policy=GroupPolicy.AUTOMATIC, parents=()):
    """A fictional catalog entry using the current offline group namespace."""
    return GroupDefinition(
        name=f"Test {local_part}",
        email=address(local_part),
        policy=policy,
        parent_emails=tuple(address(parent) for parent in parents),
    )


def catalog_for(*groups):
    return {group.email: group for group in groups}


def make_employee(**overrides):
    fields = {
        "first_name": "Sample",
        "last_name": "Employee",
        "job_title": "Support Specialist",
        "department": "Sample Department",
        "program": "Sample Program",
        "location": "Sample Campus",
        "supervisor": "Sample Supervisor",
        "start_date": date(2027, 2, 15),
        "personal_email": "employee@example.org",
    }
    fields.update(overrides)
    return Employee(**fields)


class TestGroupCatalogIntegrity(TestCase):
    """Validate local catalog construction, lookup, and parent traversal."""

    def test_duplicate_email_in_catalog_source_is_rejected(self):
        original = group_catalog.GROUP_CATALOG

        with patch.object(
            group_catalog, "_GROUPS", "First|duplicate\nSecond|duplicate"
        ):
            with self.assertRaisesRegex(ValueError, "Duplicate group email"):
                group_catalog._build_catalog()

        self.assertIs(group_catalog.GROUP_CATALOG, original)

    def test_group_policy_lookup_normalizes_case_and_whitespace(self):
        group = make_group("example-approval", GroupPolicy.IT_APPROVAL)

        with patch.object(group_catalog, "GROUP_CATALOG", catalog_for(group)):
            lookup = f"  {group.email.upper()}  "
            self.assertIs(get_group(lookup), group)
            self.assertIs(get_group_policy(lookup), GroupPolicy.IT_APPROVAL)

    def test_unknown_group_is_never_treated_as_automatic(self):
        with patch.object(group_catalog, "GROUP_CATALOG", {}):
            self.assertIsNone(get_group(address("unknown")))
            self.assertIs(
                get_group_policy(address("unknown")), GroupPolicy.MANUAL_REVIEW
            )
            self.assertEqual(inherited_parent_emails(address("unknown")), ())

    def test_shared_transitive_parent_is_returned_only_once(self):
        """A shared ancestor is traversed once even through two child paths."""
        simulated = catalog_for(
            make_group("child", parents=("left", "right")),
            make_group("left", GroupPolicy.INHERITED, parents=("shared",)),
            make_group("right", GroupPolicy.INHERITED, parents=("shared",)),
            make_group("shared", GroupPolicy.INHERITED),
        )
        original = simulated.copy()

        with patch.object(group_catalog, "GROUP_CATALOG", simulated):
            inherited = inherited_parent_emails(address("child"))

        self.assertEqual(
            inherited,
            (address("left"), address("shared"), address("right")),
        )
        self.assertEqual(len(inherited), len(set(inherited)))
        self.assertEqual(simulated, original)


class TestGroupRecommendationIntegrity(TestCase):
    """Test policy behavior with an isolated fictional catalog and employee."""

    def test_policy_partitions_preserve_review_required_and_inherited_groups(self):
        simulated = catalog_for(
            make_group("shorestaffall", parents=("test-parent",)),
            make_group("teachers", GroupPolicy.IT_APPROVAL),
            make_group("classroom_teachers", GroupPolicy.MANUAL_REVIEW),
            make_group("test-parent", GroupPolicy.INHERITED),
        )

        with patch.object(group_catalog, "GROUP_CATALOG", simulated):
            result = recommend_groups(make_employee(job_title="Teacher"))

        self.assertEqual(
            {group.email for group in result.automatic},
            {address("shorestaffall")},
        )
        self.assertEqual(
            {group.email for group in result.needs_review},
            {address("teachers"), address("classroom_teachers")},
        )
        self.assertEqual(
            {group.email for group in result.inherited},
            {address("test-parent")},
        )
        self.assertEqual(len(result.recommendations), 4)
        self.assertIs(result.automatic[0].policy, GroupPolicy.AUTOMATIC)
        self.assertTrue(result.inherited[0].inherited)
        self.assertIn("do not add directly", result.inherited[0].reason)

    def test_direct_recommendation_rejects_missing_excluded_or_inherited_group(self):
        """A catalog change must not turn a prohibited group into direct access."""
        for policy in (None, GroupPolicy.EXCLUDED, GroupPolicy.INHERITED):
            with self.subTest(policy=policy):
                allowed = make_group("shorestaffall")
                simulated = catalog_for(allowed)
                if policy is not None:
                    group = make_group("teachers", policy)
                    simulated[group.email] = group

                with patch.object(group_catalog, "GROUP_CATALOG", simulated):
                    result = recommend_groups(make_employee(job_title="Teacher"))

                self.assertEqual(
                    [group.email for group in result.recommendations],
                    [allowed.email],
                )
                self.assertEqual(result.needs_review, ())
                self.assertEqual(result.inherited, ())

    def test_unknown_and_non_inherited_parents_are_not_recommended(self):
        simulated = catalog_for(
            make_group(
                "shorestaffall",
                parents=("unknown-parent", "automatic-parent", "inherited-parent"),
            ),
            make_group("automatic-parent"),
            make_group("inherited-parent", GroupPolicy.INHERITED),
        )

        with patch.object(group_catalog, "GROUP_CATALOG", simulated):
            result = recommend_groups(make_employee())

        self.assertEqual(
            {group.email for group in result.recommendations},
            {address("shorestaffall"), address("inherited-parent")},
        )
        self.assertEqual(
            [group.email for group in result.inherited],
            [address("inherited-parent")],
        )
        self.assertNotIn(address("automatic-parent"), {
            group.email for group in result.automatic
        })

    def test_unrecognized_adult_services_location_requires_manual_review(self):
        result = recommend_groups(
            make_employee(
                department="Adult Services",
                program="Adult Services",
                location="Unrecognized Campus",
            )
        )

        self.assertEqual(
            {group.email for group in result.recommendations},
            {address("shorestaffall"), address("adult-services-all-staff")},
        )
        self.assertIn(
            "Adult Services location-specific group assignment requires IT review.",
            result.review_notes,
        )

    def test_student_services_therapist_receives_only_applicable_groups(self):
        result = recommend_groups(
            make_employee(
                job_title="Speech-Language Pathologist",
                department="Student Services",
            )
        )

        self.assertEqual(
            {group.email for group in result.recommendations},
            {address("shorestaffall"), address("ss_staff"), address("therapist")},
        )
        self.assertEqual(result.inherited, ())
        self.assertEqual(result.review_notes, ())


class TestGroupApprovalReportingIntegrity(TestCase):
    """Reject malformed audit input without altering the original audit file."""

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.path = self.directory / "onboarding_audit.jsonl"

        for name, value in (
            ("DATA_DIR", self.directory),
            ("AUDIT_FILE", self.path),
        ):
            patcher = patch.object(audit, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def assert_malformed_event_rejected(self, event, message):
        self.path.write_text(json.dumps(event) + "\n", encoding="utf-8")
        before = self.path.read_bytes()

        with self.assertRaisesRegex(GroupApprovalError, message):
            generate_group_approval_report()

        self.assertEqual(self.path.read_bytes(), before)

    def test_non_object_audit_events_are_rejected(self):
        for event in (None, [], "invalid", 42):
            with self.subTest(event=event):
                self.path.write_text(json.dumps(event) + "\n", encoding="utf-8")
                before = self.path.read_bytes()
                with self.assertRaisesRegex(ValueError, "Audit events must be JSON objects"):
                    generate_group_approval_report()
                self.assertEqual(self.path.read_bytes(), before)
                # The domain validator must independently reject nonobjects.
                with patch(
                    "src.group_approval_reporting.load_audit_events", return_value=[event],
                ):
                    with self.assertRaisesRegex(GroupApprovalError, "Invalid audit event structure"):
                        generate_group_approval_report()

    def test_group_events_with_non_object_details_are_rejected(self):
        for details in (None, [], "invalid", 42):
            with self.subTest(details=details):
                self.assert_malformed_event_rejected(
                    {"event_type": "group_review_created", "details": details},
                    "Invalid group review creation audit event",
                )

    def test_group_events_with_missing_or_invalid_ids_are_rejected(self):
        for event_details in (
            {},
            {"onboarding_id": None},
            {"onboarding_id": 42},
            {"onboarding_id": ""},
            {"onboarding_id": "   "},
        ):
            with self.subTest(event_details=event_details):
                self.assert_malformed_event_rejected(
                    {
                        "event_type": "group_review_created",
                        "details": event_details,
                    },
                    "Invalid onboarding ID in group review audit event",
                )

    def test_malformed_event_prevents_partial_report_of_valid_review(self):
        recommendations = GroupRecommendationResult(
            recommendations=(
                GroupRecommendation(
                    email="fictional-teachers@example.org",
                    name="Fictional Teachers",
                    policy=GroupPolicy.AUTOMATIC,
                    reason="Example role",
                ),
            )
        )
        start_group_approval_review(
            onboarding_id="TEST-VALID",
            employee_email="fictional.employee@example.org",
            recommendations=recommendations,
            administrator_name="Example Administrator",
        )
        self.assertEqual(generate_group_approval_report().total_reviews, 1)

        audit.record_audit_event(
            "group_decision_recorded",
            employee_email="fictional.employee@example.org",
            details={"onboarding_id": " "},
        )
        before = self.path.read_bytes()

        with self.assertRaisesRegex(
            GroupApprovalError, "Invalid onboarding ID in group review audit event"
        ):
            generate_group_approval_report()

        self.assertEqual(self.path.read_bytes(), before)
