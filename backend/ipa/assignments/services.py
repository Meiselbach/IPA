"""IPA workflow rules: assigning activities, timetable placements and attendance.

Every rule from the reference application (docs/migration/feature-inventory.md §5) is
implemented here, with the database constraints as the last line of defence against races
(unique active placement per student/weekday/slot, unique assignment per student/activity).
"""

from __future__ import annotations

import datetime as dt
import uuid
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.db.models import Count
from django.utils import timezone

from ipa.academics.selectors import tutored_student_ids
from ipa.accounts.models import User
from ipa.accounts.selectors import is_student
from ipa.activities.models import Activity, ActivitySession
from ipa.activities.selectors import taught_activity_ids, teacher_space_ids
from ipa.assignments import selectors
from ipa.assignments.models import Assignment, AssignmentEvent, Attendance, Enrollment
from ipa.audit import services as audit
from ipa.core.errors import BusinessRuleViolation, Conflict, Forbidden, NotFound
from ipa.core.permissions import Perm, Scope
from ipa.core.security import Principal
from ipa.notifications.services import notify
from ipa.schools.models import School, TimeSlot

MAX_ATTENDANCE_AGE_DAYS = 370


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


def _locked(assignment_id: uuid.UUID) -> Assignment:
    assignment = Assignment.objects.select_for_update().filter(pk=assignment_id).first()
    if assignment is None:
        raise NotFound("assignment.not_found")
    return assignment


# ---------------------------------------------------------------------- assignments


@transaction.atomic
def create_assignment(
    caller: Principal, *, student_id: uuid.UUID, activity_id: uuid.UUID, notes: str = ""
) -> Assignment:
    student = User.objects.filter(pk=student_id).exclude(status=User.Status.DEACTIVATED).first()
    if student is None or not is_student(student):
        raise NotFound("student.not_found", "Student not found")
    scopes = caller.scopes("assignments.create")
    if Scope.ALL not in scopes and not (
        Scope.GROUP in scopes
        and student.id
        in set(tutored_student_ids(caller.user_id).values_list("student_id", flat=True))
    ):
        if Scope.ALL in caller.scopes("assignments.view"):
            # The caller already sees every student (e.g. tutors): explain, don't hide.
            raise Forbidden("student.out_of_scope", "You can only assign to your own students")
        raise NotFound("student.not_found", "Student not found")
    activity = Activity.objects.filter(pk=activity_id).first()
    if activity is None:
        raise NotFound("activity.not_found")
    if activity.status != Activity.Status.PUBLISHED:
        raise BusinessRuleViolation(
            "assignment.activity_not_published", "Only published activities can be assigned"
        )
    if Assignment.objects.filter(student=student, activity=activity).exists():
        raise Conflict("assignment.duplicate", "The student already has this activity")
    try:
        with transaction.atomic():
            assignment = Assignment.objects.create(
                student=student, activity=activity, assigned_by=caller.user, notes=notes.strip()
            )
    except IntegrityError:
        raise Conflict("assignment.duplicate", "The student already has this activity") from None
    _event(
        assignment,
        "",
        Assignment.Status.ASSIGNED,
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


def _require_scope(caller: Principal, family: str, assignment: Assignment) -> None:
    """403 when the caller can see the assignment but not act on it; 404 when it is hidden."""
    if selectors.in_scope(caller, family, assignment):
        return
    if selectors.in_scope(caller, "assignments.view", assignment):
        raise Forbidden("assignment.out_of_scope", "You cannot perform this action")
    raise NotFound("assignment.not_found")


@transaction.atomic
def start_assignment(caller: Principal, assignment_id: uuid.UUID) -> Assignment:
    assignment = _locked(assignment_id)
    _require_scope(caller, "assignments.start", assignment)
    if assignment.status != Assignment.Status.ASSIGNED:
        raise BusinessRuleViolation(
            "assignment.not_assigned", "Only assigned proposals can be started"
        )
    assignment.status = Assignment.Status.IN_PROGRESS
    assignment.started_at = timezone.now()
    assignment.save()
    _event(
        assignment,
        Assignment.Status.ASSIGNED,
        Assignment.Status.IN_PROGRESS,
        actor=caller.user,
        reason=AssignmentEvent.Reason.MANUAL,
    )
    audit.record(
        "assignment.started",
        actor_id=caller.user_id,
        target_type="assignment",
        target_id=assignment.id,
    )
    return assignment


@transaction.atomic
def close_assignment(caller: Principal, assignment_id: uuid.UUID, *, completed: bool) -> Assignment:
    assignment = _locked(assignment_id)
    _require_scope(caller, "assignments.close", assignment)
    if not assignment.is_open:
        raise BusinessRuleViolation("assignment.already_closed", "The assignment is closed")
    target = Assignment.Status.COMPLETED if completed else Assignment.Status.INCOMPLETE
    previous = assignment.status
    assignment.status = target
    assignment.closed_at = timezone.now()
    assignment.closed_by = caller.user
    assignment.save()
    # Closing frees the student's timetable slots; attendance history stays attached.
    Enrollment.objects.filter(assignment=assignment, removed_at__isnull=True).update(
        removed_at=assignment.closed_at, removed_by=caller.user
    )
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


# ---------------------------------------------------------------------- placements


def _get_or_create_session(activity: Activity, weekday: int, slot: TimeSlot) -> ActivitySession:
    session = ActivitySession.objects.filter(
        activity=activity, weekday=weekday, time_slot=slot
    ).first()
    if session is not None:
        return session
    try:
        with transaction.atomic():
            return ActivitySession.objects.create(
                activity=activity,
                weekday=weekday,
                time_slot=slot,
                space_id=activity.space_id,
                instructor_id=activity.created_by_id,
            )
    except IntegrityError:
        # Created concurrently by another request: use that one.
        return ActivitySession.objects.get(activity=activity, weekday=weekday, time_slot=slot)


def _slot_conflict(student_id: uuid.UUID, weekday: int, slot: TimeSlot) -> Enrollment | None:
    return (
        Enrollment.objects.filter(
            student_id=student_id, weekday=weekday, time_slot=slot, removed_at__isnull=True
        )
        .select_related("activity")
        .first()
    )


@transaction.atomic
def place(
    caller: Principal,
    *,
    school: School,
    assignment_id: uuid.UUID,
    weekday: int,
    time_slot_id: uuid.UUID,
) -> Enrollment:
    assignment = _locked(assignment_id)
    manage_all = caller.has(Perm.ENROLLMENTS_MANAGE_ALL)
    if not manage_all and not (
        caller.has(Perm.ENROLLMENTS_SELF) and assignment.student_id == caller.user_id
    ):
        raise NotFound("assignment.not_found")
    if not assignment.is_open:
        raise BusinessRuleViolation(
            "enrollment.assignment_closed", "Closed assignments cannot be placed"
        )
    activity = assignment.activity
    if activity.status != Activity.Status.PUBLISHED:
        raise BusinessRuleViolation("enrollment.activity_not_published")
    if weekday not in school.teaching_weekdays:
        raise BusinessRuleViolation("enrollment.weekday_not_allowed", params={"weekday": weekday})
    slot = TimeSlot.objects.filter(pk=time_slot_id, is_active=True).first()
    if slot is None:
        raise BusinessRuleViolation("enrollment.time_slot_not_available")

    session = _get_or_create_session(activity, weekday, slot)
    session = (
        ActivitySession.objects.select_for_update(of=("self",))
        .select_related("space")
        .get(pk=session.pk)
    )
    if session.status != ActivitySession.Status.OPEN:
        raise BusinessRuleViolation("enrollment.session_cancelled", "This session is cancelled")
    if Enrollment.objects.filter(
        assignment=assignment, session=session, removed_at__isnull=True
    ).exists():
        raise Conflict("enrollment.already_placed", "Already placed on this day")
    existing = _slot_conflict(assignment.student_id, weekday, slot)
    if existing is not None:
        raise Conflict(
            "enrollment.slot_taken",
            "Another proposal is already in this slot",
            params={"activity_title": existing.activity.title},
        )
    if school.enforce_capacity and session.space is not None:
        enrolled = Enrollment.objects.filter(session=session, removed_at__isnull=True).count()
        if enrolled >= session.space.capacity:
            raise Conflict(
                "enrollment.session_full",
                "The session is full",
                params={"capacity": session.space.capacity},
            )
    try:
        with transaction.atomic():
            enrollment = Enrollment.objects.create(
                assignment=assignment,
                session=session,
                student_id=assignment.student_id,
                activity_id=assignment.activity_id,
                weekday=weekday,
                time_slot=slot,
                enrolled_by=caller.user,
            )
    except IntegrityError:
        # Lost a race against a concurrent placement: report the same conflict as above.
        raise Conflict(
            "enrollment.slot_taken", "Another proposal is already in this slot"
        ) from None
    audit.record(
        "enrollment.created",
        actor_id=caller.user_id,
        target_type="enrollment",
        target_id=enrollment.id,
        metadata={"assignment_id": assignment.id, "weekday": weekday},
    )
    return enrollment


@transaction.atomic
def remove_placement(caller: Principal, enrollment_id: uuid.UUID) -> Enrollment:
    enrollment = (
        Enrollment.objects.select_for_update()
        .select_related("assignment")
        .filter(pk=enrollment_id, removed_at__isnull=True)
        .first()
    )
    if enrollment is None:
        raise NotFound("enrollment.not_found")
    manage_all = caller.has(Perm.ENROLLMENTS_MANAGE_ALL)
    if not manage_all and not (
        caller.has(Perm.ENROLLMENTS_SELF) and enrollment.student_id == caller.user_id
    ):
        raise NotFound("enrollment.not_found")
    if not enrollment.assignment.is_open:
        raise BusinessRuleViolation("enrollment.assignment_closed")
    enrollment.removed_at = timezone.now()
    enrollment.removed_by = caller.user
    enrollment.save(update_fields=["removed_at", "removed_by", "updated_at"])
    audit.record(
        "enrollment.removed",
        actor_id=caller.user_id,
        target_type="enrollment",
        target_id=enrollment.id,
    )
    return enrollment


# ---------------------------------------------------------------------- attendance


def school_today(school: School) -> dt.date:
    return timezone.now().astimezone(ZoneInfo(school.timezone)).date()


def _may_mark_class(caller: Principal, enrollment: Enrollment) -> bool:
    scopes = caller.scopes("attendance.mark")
    if Scope.ALL in scopes:
        return True
    if Scope.TAUGHT not in scopes:
        return False
    uid = caller.user_id
    session = enrollment.session
    return (
        session.instructor_id == uid
        or (
            session.space_id is not None
            and teacher_space_ids(uid).filter(space_id=session.space_id).exists()
        )
        or taught_activity_ids(uid).filter(id=enrollment.activity_id).exists()
    )


def _may_check_presence(caller: Principal, enrollment: Enrollment) -> bool:
    scopes = caller.scopes("presence.check")
    if Scope.ALL in scopes:
        return True
    return (
        Scope.GROUP in scopes
        and tutored_student_ids(caller.user_id).filter(student_id=enrollment.student_id).exists()
    )


@transaction.atomic
def set_attendance(
    caller: Principal,
    *,
    school: School,
    enrollment_id: uuid.UUID,
    date: dt.date,
    present: bool,
    kind: str,
) -> Enrollment:
    enrollment = (
        Enrollment.objects.select_related("session", "assignment")
        .filter(pk=enrollment_id, removed_at__isnull=True)
        .first()
    )
    if enrollment is None:
        raise NotFound("enrollment.not_found")
    allowed = (
        _may_mark_class(caller, enrollment)
        if kind == Attendance.Kind.CLASS
        else _may_check_presence(caller, enrollment)
    )
    if not allowed:
        if selectors.in_scope(caller, "assignments.view", enrollment.assignment):
            raise Forbidden("enrollment.out_of_scope", "You cannot mark this student")
        raise NotFound("enrollment.not_found")
    assignment = _locked(enrollment.assignment_id)
    if not assignment.is_open:
        raise BusinessRuleViolation(
            "attendance.assignment_closed", "Attendance cannot change on a closed assignment"
        )
    today = school_today(school)
    if date.weekday() != enrollment.weekday:
        raise BusinessRuleViolation("attendance.wrong_weekday")
    if date > today or (today - date).days > MAX_ATTENDANCE_AGE_DAYS:
        raise BusinessRuleViolation("attendance.date_out_of_range")

    if present:
        _, created = Attendance.objects.get_or_create(
            enrollment=enrollment, date=date, kind=kind, defaults={"recorded_by": caller.user}
        )
        if (
            created
            and kind == Attendance.Kind.CLASS
            and assignment.status == Assignment.Status.ASSIGNED
        ):
            # Reference rule: the first attended class starts the assignment.
            assignment.status = Assignment.Status.IN_PROGRESS
            assignment.started_at = timezone.now()
            assignment.save()
            _event(
                assignment,
                Assignment.Status.ASSIGNED,
                Assignment.Status.IN_PROGRESS,
                actor=caller.user,
                reason=AssignmentEvent.Reason.ATTENDANCE,
            )
    else:
        Attendance.objects.filter(enrollment=enrollment, date=date, kind=kind).delete()
        if kind == Attendance.Kind.CLASS:
            _maybe_unstart(assignment, caller.user)
    audit.record(
        "attendance.recorded" if present else "attendance.removed",
        actor_id=caller.user_id,
        target_type="enrollment",
        target_id=enrollment.id,
        metadata={"date": date.isoformat(), "kind": kind},
    )
    return enrollment


def _maybe_unstart(assignment: Assignment, actor: User) -> None:
    """Reference rule: removing the last attended class undoes an attendance-based start."""
    if assignment.status != Assignment.Status.IN_PROGRESS:
        return
    remaining = Attendance.objects.filter(
        enrollment__assignment=assignment, kind=Attendance.Kind.CLASS
    ).exists()
    last_start = (
        assignment.events.filter(to_status=Assignment.Status.IN_PROGRESS)
        .order_by("-created_at")
        .first()
    )
    if not remaining and last_start and last_start.reason == AssignmentEvent.Reason.ATTENDANCE:
        assignment.status = Assignment.Status.ASSIGNED
        assignment.started_at = None
        assignment.save()
        _event(
            assignment,
            Assignment.Status.IN_PROGRESS,
            Assignment.Status.ASSIGNED,
            actor=actor,
            reason=AssignmentEvent.Reason.ATTENDANCE_UNDONE,
        )


def occupancy(activity_ids: list[uuid.UUID]) -> dict[tuple[uuid.UUID, int, uuid.UUID], int]:
    rows = (
        Enrollment.objects.filter(activity_id__in=activity_ids, removed_at__isnull=True)
        .values("activity_id", "weekday", "time_slot_id")
        .annotate(n=Count("id"))
    )
    return {(r["activity_id"], r["weekday"], r["time_slot_id"]): r["n"] for r in rows}
