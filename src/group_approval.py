
"""Local Google Workspace group recommendation approval workflow.

All decisions are local and audit-backed. This module does not access
Google Workspace or modify group memberships.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from src.audit import load_audit_events, record_audit_event
from src.group_catalog import GroupPolicy
from src.group_recommendations import GroupRecommendation, GroupRecommendationResult
from src.input_validation import clean_text, validate_email


class GroupDecision(StrEnum):
    NOT_REVIEWED = "not_reviewed"
    APPROVED = "approved"
    REJECTED = "rejected"
    DEFERRED = "deferred"


class GroupReviewStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class GroupApprovalError(ValueError):
    """Raised when a group review operation violates approval rules."""


@dataclass
class GroupApproval:
    group_email: str
    group_name: str
    policy: GroupPolicy
    reason: str
    decision: GroupDecision = GroupDecision.NOT_REVIEWED


@dataclass
class GroupApprovalReview:
    onboarding_id: str
    employee_email: str
    groups: dict[str, GroupApproval] = field(default_factory=dict)
    status: GroupReviewStatus = GroupReviewStatus.IN_PROGRESS
    # Derived from persisted events, not a second source of truth.
    revision: int = field(default=0, repr=False)
    reopen_count: int = field(default=0, repr=False)

    @property
    def unresolved_groups(self) -> tuple[GroupApproval, ...]:
        return tuple(
            group
            for group in self.groups.values()
            if group.decision not in {
                GroupDecision.APPROVED,
                GroupDecision.REJECTED,
            }
        )

    @property
    def can_complete(self) -> bool:
        return bool(self.groups) and not self.unresolved_groups


GROUP_EVENT_TYPES = frozenset({
    "group_review_created",
    "group_decision_recorded",
    "group_decision_changed",
    "group_review_completed",
    "group_review_reopened",
})


def _validated_text(value: object, message: str, *, optional: bool = False) -> str:
    """Validate bounded, single-line attribution and audit text."""
    try:
        return clean_text(value, allow_empty=optional, max_length=1024)
    except ValueError as exc:
        raise GroupApprovalError(message) from exc


def _validated_email(value: object, message: str) -> str:
    """Normalize conventional mailbox identifiers without a directory lookup."""
    try:
        return validate_email(value).casefold()
    except ValueError as exc:
        raise GroupApprovalError(message) from exc


def _validate_count(value: object, expected: int, message: str) -> None:
    # bool and float can compare equal to ints; they are not audit counts.
    if type(value) is not int or value != expected:
        raise GroupApprovalError(message)


def _require_current_review(review: GroupApprovalReview) -> None:
    """Reject drafts, modified objects, and stale snapshots before appending."""
    current = restore_group_approval_review(onboarding_id=review.onboarding_id)
    if current != review:
        raise GroupApprovalError("Group review has changed. Restore it again before saving.")


def create_group_approval_review(
    *,
    onboarding_id: str,
    employee_email: str,
    recommendations: GroupRecommendationResult,
) -> GroupApprovalReview:
    """Build a non-persisted draft; use start_group_approval_review to save it."""
    onboarding_id = _validated_text(onboarding_id, "Onboarding ID is required and must be valid.")
    employee_email = _validated_email(employee_email, "Employee email is required and must be valid.")

    groups: dict[str, GroupApproval] = {}
    if not isinstance(recommendations, GroupRecommendationResult) or not isinstance(recommendations.recommendations, tuple):
        raise GroupApprovalError("Invalid group recommendation result.")

    for recommendation in recommendations.recommendations:
        if not isinstance(recommendation, GroupRecommendation) or type(recommendation.inherited) is not bool:
            raise GroupApprovalError("Invalid group recommendation entry.")
        if not isinstance(recommendation.policy, GroupPolicy):
            raise GroupApprovalError("Unsupported group policy: invalid actionable policy.")
        if recommendation.inherited or recommendation.policy in {
            GroupPolicy.INHERITED,
            GroupPolicy.EXCLUDED,
        }:
            continue

        email = _validated_email(
            recommendation.email, "Group email cannot be empty or invalid."
        )
        name = _validated_text(recommendation.name, "Invalid recommended group name.")
        reason = _validated_text(recommendation.reason, "Invalid recommended group reason.")

        if email in groups:
            raise GroupApprovalError(
                f"Duplicate group recommendation: {email}"
            )

        groups[email] = GroupApproval(
            group_email=email,
            group_name=name,
            policy=recommendation.policy,
            reason=reason,
        )

    return GroupApprovalReview(
        onboarding_id=onboarding_id,
        employee_email=employee_email,
        groups=groups,
    )


def start_group_approval_review(
    *,
    onboarding_id: str,
    employee_email: str,
    recommendations: GroupRecommendationResult,
    administrator_name: str,
) -> GroupApprovalReview:
    """Start a new audited review, rejecting existing onboarding IDs."""
    administrator_name = _validated_text(administrator_name, "Administrator name is required and must be valid.")

    review = create_group_approval_review(
        onboarding_id=onboarding_id,
        employee_email=employee_email,
        recommendations=recommendations,
    )

    reviews = validate_group_review_history(load_audit_events())
    if review.onboarding_id in reviews:
        raise GroupApprovalError(
            f"A group approval review already exists for onboarding ID: {review.onboarding_id}"
        )

    groups = [
        {
            "group_email": group.group_email,
            "group_name": group.group_name,
            "group_policy": group.policy.value,
            "reason": group.reason,
            "decision": group.decision.value,
        }
        for group in review.groups.values()
    ]

    record_audit_event(
        "group_review_created",
        employee_email=review.employee_email,
        details={
            "onboarding_id": review.onboarding_id,
            "administrator_name": administrator_name,
            "new_status": review.status.value,
            "total_groups": len(groups),
            "groups": groups,
        },
    )

    review.revision = 1
    return review


def _restore_creation_event(
    event: dict,
    onboarding_id: str,
) -> GroupApprovalReview:
    """Reconstruct the initial review from its creation event."""
    details = event["details"]
    employee_email = event.get("employee_email")

    normalized_email = _validated_email(
        employee_email, "Invalid employee email in group review audit event."
    )
    if employee_email != normalized_email:
        raise GroupApprovalError("Employee email is not normalized in group review audit event.")

    if details.get("new_status") != GroupReviewStatus.IN_PROGRESS.value:
        raise GroupApprovalError("Invalid initial group review status.")

    saved_groups = details.get("groups")

    if not isinstance(saved_groups, list):
        raise GroupApprovalError(
            "Invalid group list in group review audit event."
        )

    _validate_count(
        details.get("total_groups"), len(saved_groups),
        "Group count does not match the creation audit event.",
    )

    groups: dict[str, GroupApproval] = {}

    for saved_group in saved_groups:
        if not isinstance(saved_group, dict):
            raise GroupApprovalError(
                "Invalid group entry in creation audit event."
            )

        group_email = saved_group.get("group_email")
        group_name = saved_group.get("group_name")
        group_policy = saved_group.get("group_policy")
        reason = saved_group.get("reason")
        decision = saved_group.get("decision")

        normalized_email = _validated_email(
            group_email, "Invalid group email in creation audit event."
        )
        _validated_text(group_name, "Invalid group name in creation audit event.")
        _validated_text(reason, "Invalid group reason in creation audit event.")

        try:
            policy = GroupPolicy(group_policy)
            restored_decision = GroupDecision(decision)
        except (ValueError, TypeError) as exc:
            raise GroupApprovalError(
                "Invalid group policy or decision in creation audit event."
            ) from exc

        if policy not in {
            GroupPolicy.AUTOMATIC,
            GroupPolicy.IT_APPROVAL,
            GroupPolicy.MANUAL_REVIEW,
        }:
            raise GroupApprovalError(
                "Non-actionable group in creation audit event."
            )

        if restored_decision is not GroupDecision.NOT_REVIEWED:
            raise GroupApprovalError(
                "Creation audit event contains a non-initial decision."
            )

        if normalized_email != group_email:
            raise GroupApprovalError(
                "Group email is not normalized in creation audit event."
            )

        if normalized_email in groups:
            raise GroupApprovalError(
                f"Duplicate group in creation audit event: "
                f"{normalized_email}"
            )

        groups[normalized_email] = GroupApproval(
            group_email=normalized_email,
            group_name=group_name,
            policy=policy,
            reason=reason,
            decision=restored_decision,
        )

    return GroupApprovalReview(
        onboarding_id=onboarding_id,
        employee_email=employee_email,
        groups=groups,
        status=GroupReviewStatus.IN_PROGRESS,
        revision=1,
    )


def _replay_decision_event(
    review: GroupApprovalReview,
    event: dict,
) -> None:
    """Apply one audited decision after validating its transition."""
    if review.status is GroupReviewStatus.COMPLETED:
        raise GroupApprovalError(
            "Decision event occurred after completion without reopening."
        )

    details = event["details"]
    event_type = event["event_type"]
    group_email = details.get("group_email")

    if not isinstance(group_email, str):
        raise GroupApprovalError(
            "Invalid group email in decision audit event."
        )

    group = review.groups.get(group_email)

    if group is None:
        raise GroupApprovalError(
            f"Unknown group in decision audit event: {group_email}"
        )

    if (
        details.get("group_name") != group.group_name
        or details.get("group_policy") != group.policy.value
    ):
        raise GroupApprovalError("Group metadata does not match the creation snapshot.")

    try:
        previous_decision = GroupDecision(
            details.get("previous_decision")
        )
        new_decision = GroupDecision(
            details.get("new_decision")
        )
    except (ValueError, TypeError) as exc:
        raise GroupApprovalError(
            "Invalid decision in audit event."
        ) from exc

    if previous_decision is not group.decision:
        raise GroupApprovalError(
            "Decision history does not match previous state."
        )

    if new_decision is GroupDecision.NOT_REVIEWED:
        raise GroupApprovalError(
            "Cannot replay NOT_REVIEWED as a new decision."
        )

    if new_decision is previous_decision:
        raise GroupApprovalError(
            "Decision audit event does not change the decision."
        )

    if event_type == "group_decision_recorded":
        if previous_decision is not GroupDecision.NOT_REVIEWED:
            raise GroupApprovalError(
                "Initial decision event has an invalid previous state."
            )

    else:  # Only the two decision event types reach this function.
        if previous_decision is GroupDecision.NOT_REVIEWED:
            raise GroupApprovalError(
                "Changed decision event has no previous decision."
            )

        _validated_text(
            details.get("change_reason"), "Decision change audit event requires a reason."
        )

    group.decision = new_decision


def _replay_completion_event(
    review: GroupApprovalReview,
    event: dict,
) -> None:
    """Validate completion against the decisions at that point in time."""
    details = event["details"]

    if review.status is not GroupReviewStatus.IN_PROGRESS:
        raise GroupApprovalError(
            "Review completion event has an invalid current status."
        )

    if (
        details.get("previous_status")
        != GroupReviewStatus.IN_PROGRESS.value
        or details.get("new_status")
        != GroupReviewStatus.COMPLETED.value
    ):
        raise GroupApprovalError(
            "Invalid completion status transition."
        )

    _validate_count(
        details.get("total_groups"), len(review.groups),
        "Invalid group count in completion audit event.",
    )

    if not review.can_complete:
        raise GroupApprovalError(
            "Completion event contains unresolved groups."
        )

    approved = sorted(
        group.group_email
        for group in review.groups.values()
        if group.decision is GroupDecision.APPROVED
    )
    rejected = sorted(
        group.group_email
        for group in review.groups.values()
        if group.decision is GroupDecision.REJECTED
    )

    if (
        details.get("approved_groups") != approved
        or details.get("rejected_groups") != rejected
    ):
        raise GroupApprovalError(
            "Completion audit event does not match group decisions."
        )

    review.status = GroupReviewStatus.COMPLETED


def _replay_reopening_event(
    review: GroupApprovalReview,
    event: dict,
) -> None:
    """Reopen a completed review without changing existing decisions."""
    details = event["details"]

    if review.status is not GroupReviewStatus.COMPLETED:
        raise GroupApprovalError(
            "Reopening event requires a completed review."
        )

    if (
        details.get("previous_status")
        != GroupReviewStatus.COMPLETED.value
        or details.get("new_status")
        != GroupReviewStatus.IN_PROGRESS.value
    ):
        raise GroupApprovalError(
            "Invalid reopening status transition."
        )

    _validate_count(
        details.get("total_groups"), len(review.groups),
        "Invalid group count in reopening audit event.",
    )

    _validated_text(details.get("reopen_reason"), "Reopening audit event requires a reason.")

    review.status = GroupReviewStatus.IN_PROGRESS
    review.reopen_count += 1


def validate_group_review_history(events: list[dict]) -> dict[str, GroupApprovalReview]:
    """Validate and replay every group event in one supplied audit snapshot.

    Unrelated audit event types are ignored. Orphaned group events, invalid
    identifiers or attribution, and inconsistent transitions fail closed.
    """
    reviews: dict[str, GroupApprovalReview] = {}
    # Group events in stored order while checking structure and stable identity.
    streams: dict[str, list[dict]] = {}
    for event in events:
        if not isinstance(event, dict):
            raise GroupApprovalError("Invalid audit event structure.")
        event_type = event.get("event_type")
        if not isinstance(event_type, str):
            raise GroupApprovalError("Invalid audit event type.")
        if event_type not in GROUP_EVENT_TYPES:
            if event_type.startswith(("group_review_", "group_decision_")):
                raise GroupApprovalError("Unsupported group review audit event type.")
            continue
        details = event.get("details")
        if not isinstance(details, dict):
            if event_type == "group_review_created":
                raise GroupApprovalError("Invalid group review creation audit event.")
            raise GroupApprovalError("Invalid group review audit event details.")
        identifier = details.get("onboarding_id")
        normalized = _validated_text(identifier, "Invalid onboarding ID in group review audit event.")
        if identifier != normalized:
            raise GroupApprovalError("Invalid onboarding ID in group review audit event.")
        streams.setdefault(identifier, []).append(event)

    for identifier, stream in streams.items():
        creations = [event for event in stream if event["event_type"] == "group_review_created"]
        if not creations:
            raise GroupApprovalError("Group review events exist without a review creation event.")
        if len(creations) != 1:
            raise GroupApprovalError(f"Duplicate group review creation events for: {identifier}")
        if stream[0] is not creations[0]:
            raise GroupApprovalError("Group review events occurred before creation.")

        review = _restore_creation_event(creations[0], identifier)
        # The old writer included administrator_name on all five event types.
        for event in stream:
            details = event["details"]
            _validated_text(details.get("administrator_name"), "Invalid administrator name in group review audit event.")
            _validated_text(details.get("notes", ""), "Invalid notes in group review audit event.", optional=True)
            if event is creations[0]:
                continue
            if event.get("employee_email") != review.employee_email:
                raise GroupApprovalError("Employee email mismatch in group review audit event.")
            event_type = event["event_type"]
            if event_type in {"group_decision_recorded", "group_decision_changed"}:
                _replay_decision_event(review, event)
                _validated_text(details.get("change_reason", ""), "Invalid decision change reason in audit event.", optional=True)
            elif event_type == "group_review_completed":
                _replay_completion_event(review, event)
            else:
                _replay_reopening_event(review, event)
            review.revision += 1
        reviews[identifier] = review

    return reviews


def restore_group_approval_review(
    *,
    onboarding_id: str,
) -> GroupApprovalReview:
    """Restore a review only from a validated audit snapshot."""
    requested_id = _validated_text(onboarding_id, "Onboarding ID is required and must be valid.")
    reviews = validate_group_review_history(load_audit_events())
    if requested_id not in reviews:
        raise GroupApprovalError(
            f"No group approval review exists for onboarding ID: {requested_id}"
        )
    return reviews[requested_id]


def record_group_decision(
    review: GroupApprovalReview,
    *,
    group_email: str,
    decision: GroupDecision,
    administrator_name: str,
    notes: str = "",
    change_reason: str = "",
) -> None:
    """Record a decision before changing its in-memory state."""
    if review.status is GroupReviewStatus.COMPLETED:
        raise GroupApprovalError(
            "Completed reviews must be reopened before changes."
        )

    email = _validated_email(group_email, "Invalid group email.")
    group = review.groups.get(email)

    if group is None:
        raise GroupApprovalError(
            f"Group is not eligible for approval: {email}"
        )

    administrator_name = _validated_text(administrator_name, "Administrator name is required and must be valid.")

    try:
        new_decision = GroupDecision(decision)
    except (ValueError, TypeError) as exc:
        raise GroupApprovalError("Invalid group decision.") from exc

    if new_decision is GroupDecision.NOT_REVIEWED:
        raise GroupApprovalError(
            "NOT_REVIEWED cannot be selected as a decision."
        )

    previous_decision = group.decision

    if previous_decision is new_decision:
        raise GroupApprovalError(
            "The group already has this decision."
        )

    is_change = previous_decision is not GroupDecision.NOT_REVIEWED

    change_reason = _validated_text(
        change_reason, "A reason is required when changing a previous decision; use valid single-line text.",
        optional=not is_change,
    )
    notes = _validated_text(notes, "Invalid group decision notes.", optional=True)
    _require_current_review(review)

    event_type = (
        "group_decision_changed"
        if is_change
        else "group_decision_recorded"
    )

    record_audit_event(
        event_type,
        employee_email=review.employee_email,
        details={
            "onboarding_id": review.onboarding_id,
            "group_email": group.group_email,
            "group_name": group.group_name,
            "group_policy": group.policy.value,
            "previous_decision": previous_decision.value,
            "new_decision": new_decision.value,
            "administrator_name": administrator_name,
            "notes": notes,
            "change_reason": change_reason,
        },
    )

    group.decision = new_decision
    review.revision += 1


def complete_group_approval_review(
    review: GroupApprovalReview,
    *,
    administrator_name: str,
    notes: str = "",
) -> None:
    """Complete a review only after all groups have final decisions."""
    if review.status is GroupReviewStatus.COMPLETED:
        raise GroupApprovalError(
            "This group approval review is already completed."
        )

    administrator_name = _validated_text(administrator_name, "Administrator name is required and must be valid.")

    if not review.can_complete:
        raise GroupApprovalError(
            "Every group must be approved or rejected before completion."
        )

    notes = _validated_text(notes, "Invalid group review notes.", optional=True)
    _require_current_review(review)

    approved_groups = sorted(
        group.group_email
        for group in review.groups.values()
        if group.decision is GroupDecision.APPROVED
    )
    rejected_groups = sorted(
        group.group_email
        for group in review.groups.values()
        if group.decision is GroupDecision.REJECTED
    )

    record_audit_event(
        "group_review_completed",
        employee_email=review.employee_email,
        details={
            "onboarding_id": review.onboarding_id,
            "administrator_name": administrator_name,
            "notes": notes,
            "previous_status": review.status.value,
            "new_status": GroupReviewStatus.COMPLETED.value,
            "total_groups": len(review.groups),
            "approved_groups": approved_groups,
            "rejected_groups": rejected_groups,
        },
    )

    review.status = GroupReviewStatus.COMPLETED
    review.revision += 1


def reopen_group_approval_review(
    review: GroupApprovalReview,
    *,
    administrator_name: str,
    reopen_reason: str,
    notes: str = "",
) -> None:
    """Reopen a completed review while preserving existing decisions."""
    if review.status is not GroupReviewStatus.COMPLETED:
        raise GroupApprovalError(
            "Only completed group approval reviews can be reopened."
        )

    administrator_name = _validated_text(administrator_name, "Administrator name is required and must be valid.")

    reopen_reason = _validated_text(reopen_reason, "A reason is required to reopen a completed review; use valid single-line text.")
    notes = _validated_text(notes, "Invalid group review notes.", optional=True)
    _require_current_review(review)

    record_audit_event(
        "group_review_reopened",
        employee_email=review.employee_email,
        details={
            "onboarding_id": review.onboarding_id,
            "administrator_name": administrator_name,
            "reopen_reason": reopen_reason,
            "notes": notes,
            "previous_status": GroupReviewStatus.COMPLETED.value,
            "new_status": GroupReviewStatus.IN_PROGRESS.value,
            "total_groups": len(review.groups),
        },
    )

    review.status = GroupReviewStatus.IN_PROGRESS
    review.revision += 1
    review.reopen_count += 1
