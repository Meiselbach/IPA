"""IPA assignment rules (reference branch `codex/upload-clean`).

Assignments start "En curs". The administration can assign any available proposal; a teacher
assigns proposals usable in their rooms to students who booked their slots (normally while
taking attendance). Teachers of the proposal and the administration close it as
"Finalitzada" (COMPLETED) or "Tancada" (INCOMPLETE).
"""

from __future__ import annotations

import uuid

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from ipa.accounts.models import User
from ipa.accounts.selectors import is_student
from ipa.activities.models import Activity
from ipa.activities.selectors import slot_space_ids, teacher_space_ids
from ipa.assignments import selectors
from ipa.assignments.models import Assignment, AssignmentEvent
from ipa.audit import services as audit
from ipa.core.errors import BusinessRuleViolation, Conflict, Forbidden, NotFound
from ipa.core.permissions import Scope
from ipa.core.security import Principal
from ipa.notifications.services import notify


def _event(
    assignment: Assignment, from_status: str, to_status: str, *, actor: User | None, reason: str
) -> None:
    AssignmentEvent.objects.create(
        assignment=assignment,
        from_status=from_status,
        to_status=to_status,
        actor=actor,
        reason=reason,
    )


def locked(assignment_id: uuid.UUID) -> Assignment:
    assignment = Assignment.objects.select_for_update().filter(pk=assignment_id).first()
    if assignment is None:
        raise NotFound("assignment.not_found")
    return assignment


def teacher_can_use(user_id: uuid.UUID, activity: Activity) -> bool:
    """A teacher may assign proposals of their rooms, or A la carta of those rooms' àmbits."""
    from ipa.spaces.models import Space

    rooms = Space.objects.filter(
        Q(pk__in=teacher_space_ids(user_id)) | Q(pk__in=slot_space_ids(user_id))
    )
    if activity.is_a_la_carta:
        return rooms.filter(ambit_id=activity.ambit_id).exists()
    return activity.created_by_id == user_id or (
        activity.space_id is not None and rooms.filter(pk=activity.space_id).exists()
    )


@transaction.atomic
def create_assignment(
    caller: Principal, *, student_id: uuid.UUID, activity_id: uuid.UUID, notes: str = ""
) -> Assignment:
    student = User.objects.filter(pk=student_id).exclude(status=User.Status.DEACTIVATED).first()
    if student is None or not is_student(student):
        raise NotFound("student.not_found", "Student not found")
    activity = Activity.objects.filter(pk=activity_id).first()
    if activity is None:
        raise NotFound("activity.not_found")
    scopes = caller.scopes("assignments.create")
    if Scope.ALL not in scopes:
        from ipa.assignments.selectors import taught_student_condition

        taught = User.objects.filter(taught_student_condition(caller.user_id), pk=student.id)
        if Scope.TAUGHT not in scopes or not taught.exists():
            if Scope.ALL in caller.scopes("assignments.view"):
                raise Forbidden("student.out_of_scope", "You can only assign to your students")
            raise NotFound("student.not_found", "Student not found")
        if not teacher_can_use(caller.user_id, activity):
            raise Forbidden("activity.not_in_your_rooms", "This proposal is not in your rooms")
    if not activity.is_assignable:
        raise BusinessRuleViolation(
            "assignment.activity_not_available", "Only available proposals can be assigned"
        )
    existing = Assignment.objects.filter(student=student, activity=activity).first()
    if existing is not None:
        if existing.is_open:
            return existing
        raise Conflict("assignment.duplicate", "The student already finished this proposal")
    try:
        with transaction.atomic():
            assignment = Assignment.objects.create(
                student=student, activity=activity, assigned_by=caller.user, notes=notes.strip()
            )
    except IntegrityError:
        raise Conflict("assignment.duplicate", "The student already has this proposal") from None
    _event(
        assignment,
        "",
        Assignment.Status.IN_PROGRESS,
        actor=caller.user,
        reason=AssignmentEvent.Reason.CREATED,
    )
    notify(
        student,
        "ASSIGNMENT_CREATED",
        {"assignment_id": str(assignment.id), "activity_title": activity.title},
    )
    audit.record(
        "assignment.created",
        actor_id=caller.user_id,
        target_type="assignment",
        target_id=assignment.id,
        metadata={"student_id": student.id, "activity_id": activity.id},
    )
    return assignment


def require_scope(caller: Principal, family: str, assignment: Assignment) -> None:
    """403 when the caller can see the assignment but not act on it; 404 when it is hidden."""
    if selectors.in_scope(caller, family, assignment):
        return
    if selectors.in_scope(caller, "assignments.view", assignment):
        raise Forbidden("assignment.out_of_scope", "You cannot perform this action")
    raise NotFound("assignment.not_found")


@transaction.atomic
def close_assignment(caller: Principal, assignment_id: uuid.UUID, *, completed: bool) -> Assignment:
    from ipa.scheduling.models import Booking

    assignment = locked(assignment_id)
    require_scope(caller, "assignments.close", assignment)
    if not assignment.is_open:
        raise BusinessRuleViolation("assignment.already_closed", "The assignment is closed")
    target = Assignment.Status.COMPLETED if completed else Assignment.Status.INCOMPLETE
    previous = assignment.status
    assignment.status = target
    assignment.closed_at = timezone.now()
    assignment.closed_by = caller.user
    assignment.save()
    # Future bookings of a closed proposal lose it again ("pendent de concretar"): the
    # student keeps the room reservation and can pick another proposal.
    Booking.objects.filter(
        assignment=assignment, attended_at__isnull=True, cancelled_at__isnull=True
    ).update(assignment=None)
    _event(assignment, previous, target, actor=caller.user, reason=AssignmentEvent.Reason.MANUAL)
    notify(
        assignment.student,
        "ASSIGNMENT_COMPLETED" if completed else "ASSIGNMENT_INCOMPLETE",
        {"assignment_id": str(assignment.id), "activity_title": assignment.activity.title},
    )
    audit.record(
        "assignment.closed",
        actor_id=caller.user_id,
        target_type="assignment",
        target_id=assignment.id,
        metadata={"status": target},
    )
    return assignment


def update_notes(caller: Principal, assignment_id: uuid.UUID, notes: str) -> Assignment:
    assignment = Assignment.objects.filter(pk=assignment_id).first()
    if assignment is None or not (
        selectors.in_scope(caller, "assignments.create", assignment)
        or selectors.in_scope(caller, "assignments.close", assignment)
    ):
        raise NotFound("assignment.not_found")
    assignment.notes = notes.strip()
    assignment.save(update_fields=["notes", "updated_at"])
    audit.record(
        "assignment.notes_updated",
        actor_id=caller.user_id,
        target_type="assignment",
        target_id=assignment.id,
    )
    return assignment
