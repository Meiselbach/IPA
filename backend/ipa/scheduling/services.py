"""Room timetable, bookings and attendance (reference branch `codex/upload-clean`).

Rules implemented here (docs/migration/upload-clean-delta.md §1):

* students book a weekly room slot for one date, optionally with a proposal;
* bookings are refused in the past, in closed/cancelled/full slots, twice at the same time,
  in rooms the tutor did not open to the student, or in another academic year's timetable;
* only the slot's teacher (or the date's substitute) and the administration take attendance;
  when a booking has no proposal yet, the teacher picks one, which creates the assignment;
* closing a room or cancelling a slot cancels the affected bookings and notifies students.

Database constraints (one active booking per student and time, same-school keys) are the last
line of defence against races; capacity is serialised by locking the weekly slot row.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from ipa.academics.models import AcademicYear, GroupMembership
from ipa.academics.selectors import tutored_student_ids
from ipa.accounts.models import User
from ipa.accounts.selectors import is_student
from ipa.activities.models import Activity
from ipa.activities.selectors import usable_in_space_condition
from ipa.assignments import services as assignment_services
from ipa.assignments.models import Assignment
from ipa.audit import services as audit
from ipa.core.errors import BusinessRuleViolation, Conflict, Forbidden, NotFound
from ipa.core.permissions import Perm, Scope
from ipa.core.security import Principal
from ipa.notifications.services import notify
from ipa.scheduling.models import (
    Booking,
    SlotOverride,
    SpaceClosure,
    StudentSpaceAccess,
    WeeklySlot,
    slot_minutes,
)
from ipa.schools.models import School, TimeSlot
from ipa.spaces.models import Space

MAX_ATTENDANCE_AGE_DAYS = 370


def school_today(school: School) -> dt.date:
    return timezone.now().astimezone(ZoneInfo(school.timezone)).date()


def _within_year(slot: WeeklySlot, date: dt.date) -> bool:
    year = slot.academic_year
    return year.start_date <= date <= year.end_date


def effective_teacher_id(slot: WeeklySlot, date: dt.date) -> uuid.UUID:
    override = SlotOverride.objects.filter(slot=slot, date=date).first()
    if override is not None and override.substitute_id is not None:
        return override.substitute_id
    return slot.teacher_id


def slot_is_closed(slot: WeeklySlot, date: dt.date) -> bool:
    if SlotOverride.objects.filter(slot=slot, date=date, is_cancelled=True).exists():
        return True
    return SpaceClosure.objects.filter(
        space_id=slot.space_id, date=date, time_slot_id=slot.time_slot_id
    ).exists()


def accessible_space_ids(student_id: uuid.UUID) -> set[uuid.UUID] | None:
    """Rooms the student may book; ``None`` means every room (no restriction set)."""
    ids = set(
        StudentSpaceAccess.objects.filter(student_id=student_id).values_list("space_id", flat=True)
    )
    return ids or None


def student_year_ids(student_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        GroupMembership.objects.filter(student_id=student_id, left_on__isnull=True).values_list(
            "group__academic_year_id", flat=True
        )
    )


def proposal_usable_in_slot(activity: Activity, slot: WeeklySlot) -> bool:
    if activity.academic_year_id != slot.academic_year_id:
        return False
    if activity.is_a_la_carta:
        return activity.ambit_id == slot.space.ambit_id
    return activity.space_id == slot.space_id


# ====================================================================== weekly slots


def _check_teacher(teacher_id: uuid.UUID) -> User:
    teacher = User.objects.filter(pk=teacher_id).exclude(status=User.Status.DEACTIVATED).first()
    if teacher is None:
        raise NotFound("user.not_found")
    return teacher


def create_slot(data: dict[str, Any], *, actor: User) -> WeeklySlot:
    year = AcademicYear.objects.filter(pk=data["academic_year_id"]).first()
    if year is None:
        raise NotFound("academic_year.not_found")
    time_slot = TimeSlot.objects.filter(pk=data["time_slot_id"]).first()
    if time_slot is None:
        raise NotFound("time_slot.not_found")
    space = Space.objects.filter(pk=data["space_id"]).first()
    if space is None:
        raise NotFound("space.not_found")
    try:
        with transaction.atomic():
            slot = WeeklySlot.objects.create(
                academic_year=year,
                weekday=data["weekday"],
                time_slot=time_slot,
                space=space,
                teacher=_check_teacher(data["teacher_id"]),
            )
    except IntegrityError:
        raise Conflict("weekly_slot.duplicate", "This room already has that slot") from None
    audit.record(
        "weekly_slot.created", actor_id=actor.id, target_type="weekly_slot", target_id=slot.id
    )
    return slot


def update_slot(slot: WeeklySlot, changes: dict[str, Any], *, actor: User) -> WeeklySlot:
    if changes.get("teacher_id") is not None:
        slot.teacher = _check_teacher(changes["teacher_id"])
    if changes.get("space_id") is not None and changes["space_id"] != slot.space_id:
        if slot.bookings.filter(cancelled_at__isnull=True, date__gte=timezone.localdate()).exists():
            raise BusinessRuleViolation("weekly_slot.has_bookings")
        space = Space.objects.filter(pk=changes["space_id"]).first()
        if space is None:
            raise NotFound("space.not_found")
        slot.space = space
    if changes.get("is_active") is not None:
        slot.is_active = changes["is_active"]
    try:
        with transaction.atomic():
            slot.save()
    except IntegrityError:
        raise Conflict("weekly_slot.duplicate") from None
    audit.record(
        "weekly_slot.updated",
        actor_id=actor.id,
        target_type="weekly_slot",
        target_id=slot.id,
        metadata={"fields": sorted(changes)},
    )
    return slot


def delete_slot(slot: WeeklySlot, *, actor: User) -> None:
    """Slots with booking history are deactivated instead of deleted."""
    if slot.bookings.exists():
        slot.is_active = False
        slot.save(update_fields=["is_active", "updated_at"])
    else:
        slot.delete()
    audit.record(
        "weekly_slot.removed", actor_id=actor.id, target_type="weekly_slot", target_id=slot.id
    )


def generate_default_slots(year: AcademicYear, *, school: School, actor: User | None) -> int:
    """Open every available room on every teaching day and active time slot of a year.

    The teacher is taken from the room's assigned teachers (rotating by weekday); rooms
    without teachers are skipped. Existing slots are left untouched.
    """
    created = 0
    slots = list(TimeSlot.objects.filter(is_active=True))
    for space in Space.objects.filter(is_available=True).prefetch_related("space_teachers"):
        teachers = sorted(st.teacher_id for st in space.space_teachers.all())
        if not teachers:
            continue
        for weekday in school.teaching_weekdays:
            for time_slot in slots:
                _, was_created = WeeklySlot.objects.get_or_create(
                    academic_year=year,
                    weekday=weekday,
                    time_slot=time_slot,
                    space=space,
                    defaults={"teacher_id": teachers[weekday % len(teachers)]},
                )
                created += int(was_created)
    if created:
        audit.record(
            "weekly_slot.generated",
            actor_id=actor.id if actor else None,
            target_type="academic_year",
            target_id=year.id,
            metadata={"created": created},
        )
    return created


# ====================================================================== closures and overrides


def _cancel_bookings(qs: Any, *, actor: User, reason: str) -> list[Booking]:
    bookings = list(
        qs.filter(cancelled_at__isnull=True, attended_at__isnull=True).select_related(
            "student", "slot__space"
        )
    )
    now = timezone.now()
    for booking in bookings:
        booking.cancelled_at = now
        booking.cancelled_by = actor
        booking.cancel_reason = reason
        booking.save(update_fields=["cancelled_at", "cancelled_by", "cancel_reason", "updated_at"])
    return bookings


@transaction.atomic
def create_closure(
    *, space_id: uuid.UUID, date: dt.date, time_slot_id: uuid.UUID, reason: str, actor: User
) -> tuple[SpaceClosure, int]:
    space = Space.objects.filter(pk=space_id).first()
    if space is None:
        raise NotFound("space.not_found")
    time_slot = TimeSlot.objects.filter(pk=time_slot_id).first()
    if time_slot is None:
        raise NotFound("time_slot.not_found")
    try:
        with transaction.atomic():
            closure = SpaceClosure.objects.create(
                space=space, date=date, time_slot=time_slot, reason=reason.strip(), created_by=actor
            )
    except IntegrityError:
        raise Conflict("closure.duplicate", "The room is already closed then") from None
    cancelled = _cancel_bookings(
        Booking.objects.filter(slot__space=space, time_slot=time_slot, date=date),
        actor=actor,
        reason=Booking.CancelReason.CLOSURE,
    )
    for booking in cancelled:
        notify(
            booking.student,
            "SCHEDULE_CANCELLED",
            {"date": date.isoformat(), "space_name": space.name, "reason": closure.reason},
        )
    audit.record(
        "closure.created",
        actor_id=actor.id,
        target_type="space_closure",
        target_id=closure.id,
        metadata={"cancelled_bookings": len(cancelled)},
    )
    return closure, len(cancelled)


def delete_closure(closure: SpaceClosure, *, actor: User) -> None:
    """Cancelled bookings are not restored automatically (reference behaviour)."""
    closure.delete()
    audit.record(
        "closure.deleted", actor_id=actor.id, target_type="space_closure", target_id=closure.id
    )


@transaction.atomic
def set_override(
    *,
    slot: WeeklySlot,
    date: dt.date,
    is_cancelled: bool,
    substitute_id: uuid.UUID | None,
    reason: str,
    actor: User,
) -> tuple[SlotOverride, int]:
    if not is_cancelled and substitute_id is None:
        raise BusinessRuleViolation("override.no_effect", "Choose a substitute or cancel the slot")
    if date.weekday() != slot.weekday:
        raise BusinessRuleViolation("override.wrong_weekday")
    substitute = _check_teacher(substitute_id) if substitute_id else None
    override, _ = SlotOverride.objects.update_or_create(
        slot=slot,
        date=date,
        defaults={
            "is_cancelled": is_cancelled,
            "substitute": substitute,
            "reason": reason.strip(),
            "created_by": actor,
        },
    )
    bookings = Booking.objects.filter(slot=slot, date=date)
    if is_cancelled:
        affected = _cancel_bookings(
            bookings, actor=actor, reason=Booking.CancelReason.SLOT_CANCELLED
        )
        for booking in affected:
            notify(
                booking.student,
                "SCHEDULE_CANCELLED",
                {
                    "date": date.isoformat(),
                    "space_name": slot.space.name,
                    "reason": override.reason,
                },
            )
    else:
        affected = list(bookings.filter(cancelled_at__isnull=True).select_related("student"))
        for booking in affected:
            notify(
                booking.student,
                "TEACHER_SUBSTITUTION",
                {
                    "date": date.isoformat(),
                    "space_name": slot.space.name,
                    "teacher_name": substitute.full_name if substitute else "",
                },
            )
    audit.record(
        "slot_override.saved",
        actor_id=actor.id,
        target_type="weekly_slot",
        target_id=slot.id,
        metadata={"date": date.isoformat(), "cancelled": is_cancelled, "affected": len(affected)},
    )
    return override, len(affected)


def delete_override(override: SlotOverride, *, actor: User) -> None:
    override.delete()
    audit.record(
        "slot_override.deleted",
        actor_id=actor.id,
        target_type="weekly_slot",
        target_id=override.slot_id,
    )


# ====================================================================== room access


def _require_student_scope(caller: Principal, family: str, student_id: uuid.UUID) -> User:
    """Resolve a student the caller may act on for a scoped permission family."""
    scopes = caller.scopes(family)
    student = User.objects.filter(pk=student_id).first()
    if student is None or not is_student(student):
        raise NotFound("student.not_found")
    if Scope.ALL in scopes:
        return student
    if Scope.OWN in scopes and student.id == caller.user_id:
        return student
    if (
        Scope.GROUP in scopes
        and tutored_student_ids(caller.user_id).filter(student_id=student.id).exists()
    ):
        return student
    if caller.has(Perm.ASSIGNMENTS_VIEW_ALL) or caller.has(Perm.GROUPS_VIEW_ALL):
        raise Forbidden("student.out_of_scope", "Only for students of your own group")
    raise NotFound("student.not_found")


def set_space_access(
    caller: Principal, *, student_id: uuid.UUID, space_ids: list[uuid.UUID]
) -> list[StudentSpaceAccess]:
    student = _require_student_scope(caller, "space_access.manage", student_id)
    spaces = list(Space.objects.filter(pk__in=space_ids))
    if len(spaces) != len(set(space_ids)):
        raise NotFound("space.not_found")
    with transaction.atomic():
        StudentSpaceAccess.objects.filter(student=student).exclude(space__in=spaces).delete()
        existing = set(
            StudentSpaceAccess.objects.filter(student=student).values_list("space_id", flat=True)
        )
        for space in spaces:
            if space.id not in existing:
                StudentSpaceAccess.objects.create(
                    student=student, space=space, granted_by=caller.user
                )
    audit.record(
        "space_access.updated",
        actor_id=caller.user_id,
        target_type="user",
        target_id=student.id,
        metadata={"spaces": len(spaces)},
    )
    return list(StudentSpaceAccess.objects.filter(student=student).select_related("space"))


# ====================================================================== bookings


def _validate_assignment_for_slot(
    assignment_id: uuid.UUID, *, student_id: uuid.UUID, slot: WeeklySlot
) -> Assignment:
    assignment = (
        Assignment.objects.select_related("activity")
        .filter(pk=assignment_id, student_id=student_id)
        .first()
    )
    if assignment is None:
        raise NotFound("assignment.not_found")
    if not assignment.is_open:
        raise BusinessRuleViolation("booking.assignment_closed", "This proposal is closed")
    if not proposal_usable_in_slot(assignment.activity, slot):
        raise BusinessRuleViolation("booking.proposal_not_in_room", "Not possible in this room")
    return assignment


@transaction.atomic
def create_booking(
    caller: Principal,
    *,
    school: School,
    slot_id: uuid.UUID,
    date: dt.date,
    student_id: uuid.UUID | None = None,
    assignment_id: uuid.UUID | None = None,
) -> Booking:
    student = _require_student_scope(caller, "bookings.manage", student_id or caller.user_id)
    if student.status == User.Status.DEACTIVATED:
        raise BusinessRuleViolation("student.deactivated")
    # Lock the weekly slot: concurrent bookings of the same slot are serialised (capacity).
    slot = (
        WeeklySlot.objects.select_for_update(of=("self",))
        .select_related("space", "time_slot", "academic_year")
        .filter(pk=slot_id, is_active=True)
        .first()
    )
    if slot is None:
        raise NotFound("weekly_slot.not_found")
    if date.weekday() != slot.weekday or date.weekday() not in school.teaching_weekdays:
        raise BusinessRuleViolation("booking.wrong_weekday")
    if date < school_today(school):
        raise BusinessRuleViolation("booking.past_date", "Past dates cannot be booked")
    if not _within_year(slot, date) or slot.academic_year_id not in student_year_ids(student.id):
        raise BusinessRuleViolation("booking.other_year", "This slot is not in your school year")
    allowed = accessible_space_ids(student.id)
    if allowed is not None and slot.space_id not in allowed:
        raise Forbidden("booking.room_not_assigned", "Your tutor has not assigned this room")
    if slot_is_closed(slot, date):
        raise BusinessRuleViolation("booking.closed", "The room is closed on that date")
    same_time = (
        Booking.objects.filter(
            student=student, date=date, time_slot=slot.time_slot, cancelled_at__isnull=True
        )
        .select_related("slot__space")
        .first()
    )
    if same_time is not None:
        if same_time.slot_id == slot.id and assignment_id and same_time.assignment_id is None:
            return set_booking_assignment(
                caller, booking_id=same_time.id, assignment_id=assignment_id
            )
        raise Conflict(
            "booking.time_taken",
            "You already have a booking at that time",
            params={"space_name": same_time.slot.space.name if same_time.slot else ""},
        )
    occupancy = Booking.objects.filter(slot=slot, date=date, cancelled_at__isnull=True).count()
    if occupancy >= slot.space.capacity:
        raise Conflict("booking.full", "The room is full", params={"capacity": slot.space.capacity})
    assignment = (
        _validate_assignment_for_slot(assignment_id, student_id=student.id, slot=slot)
        if assignment_id
        else None
    )
    try:
        with transaction.atomic():
            booking = Booking.objects.create(
                student=student,
                slot=slot,
                time_slot=slot.time_slot,
                date=date,
                assignment=assignment,
                booked_by=caller.user,
            )
    except IntegrityError:
        raise Conflict("booking.time_taken", "You already have a booking at that time") from None
    audit.record(
        "booking.created",
        actor_id=caller.user_id,
        target_type="booking",
        target_id=booking.id,
        metadata={"student_id": student.id, "date": date.isoformat()},
    )
    return booking


def _locked_booking(booking_id: uuid.UUID) -> Booking:
    booking = (
        Booking.objects.select_for_update(of=("self",))
        .select_related("slot__space", "slot__time_slot", "slot__academic_year", "assignment")
        .filter(pk=booking_id, cancelled_at__isnull=True)
        .first()
    )
    if booking is None or booking.slot is None:
        raise NotFound("booking.not_found")
    return booking


@transaction.atomic
def set_booking_assignment(
    caller: Principal, *, booking_id: uuid.UUID, assignment_id: uuid.UUID | None
) -> Booking:
    booking = _locked_booking(booking_id)
    _require_student_scope(caller, "bookings.manage", booking.student_id)
    if booking.attended_at is not None:
        raise BusinessRuleViolation("booking.already_attended")
    assert booking.slot is not None  # noqa: S101 - checked by _locked_booking
    booking.assignment = (
        _validate_assignment_for_slot(
            assignment_id, student_id=booking.student_id, slot=booking.slot
        )
        if assignment_id
        else None
    )
    booking.save(update_fields=["assignment", "updated_at"])
    audit.record(
        "booking.proposal_set", actor_id=caller.user_id, target_type="booking", target_id=booking.id
    )
    return booking


def _is_slot_teacher(caller: Principal, booking: Booking) -> bool:
    if booking.slot is None:
        return False
    return Scope.TAUGHT in caller.scopes("attendance.mark") and (
        effective_teacher_id(booking.slot, booking.date) == caller.user_id
    )


@transaction.atomic
def cancel_booking(caller: Principal, *, school: School, booking_id: uuid.UUID) -> Booking:
    booking = _locked_booking(booking_id)
    staff = Scope.ALL in caller.scopes("bookings.manage") or _is_slot_teacher(caller, booking)
    if not staff:
        _require_student_scope(caller, "bookings.manage", booking.student_id)
        if booking.date < school_today(school):
            raise BusinessRuleViolation("booking.past_date", "Past bookings cannot be cancelled")
    if booking.attended_at is not None:
        raise BusinessRuleViolation("booking.already_attended", "Remove the attendance first")
    booking.cancelled_at = timezone.now()
    booking.cancelled_by = caller.user
    booking.cancel_reason = (
        Booking.CancelReason.STUDENT
        if booking.student_id == caller.user_id
        else Booking.CancelReason.STAFF
    )
    booking.save(update_fields=["cancelled_at", "cancelled_by", "cancel_reason", "updated_at"])
    audit.record(
        "booking.cancelled", actor_id=caller.user_id, target_type="booking", target_id=booking.id
    )
    return booking


def _may_mark(caller: Principal, booking: Booking) -> bool:
    return Scope.ALL in caller.scopes("attendance.mark") or _is_slot_teacher(caller, booking)


@transaction.atomic
def set_attendance(  # noqa: PLR0912, PLR0915 - ordered attendance rules
    caller: Principal,
    *,
    school: School,
    booking_id: uuid.UUID,
    present: bool,
    assignment_id: uuid.UUID | None = None,
    activity_id: uuid.UUID | None = None,
) -> Booking:
    booking = _locked_booking(booking_id)
    if not _may_mark(caller, booking):
        if caller.has(Perm.SCHEDULE_VIEW_ALL):
            raise Forbidden("attendance.not_your_slot", "Only the slot's teacher takes attendance")
        raise NotFound("booking.not_found")
    today = school_today(school)
    if booking.date > today or (today - booking.date).days > MAX_ATTENDANCE_AGE_DAYS:
        raise BusinessRuleViolation("attendance.date_out_of_range")
    assert booking.slot is not None  # noqa: S101 - checked by _locked_booking
    if present:
        if assignment_id or activity_id:
            if booking.attended_at is not None:
                raise BusinessRuleViolation("booking.already_attended")
            if assignment_id:
                assignment = _validate_assignment_for_slot(
                    assignment_id, student_id=booking.student_id, slot=booking.slot
                )
            else:
                assert activity_id is not None  # noqa: S101
                activity = Activity.objects.filter(pk=activity_id).first()
                if activity is None:
                    raise NotFound("activity.not_found")
                if not proposal_usable_in_slot(activity, booking.slot):
                    raise BusinessRuleViolation("booking.proposal_not_in_room")
                assignment = assignment_services.create_assignment(
                    caller, student_id=booking.student_id, activity_id=activity.id
                )
                if not assignment.is_open:
                    raise BusinessRuleViolation("booking.assignment_closed")
            booking.assignment = assignment
        if booking.assignment is None:
            raise BusinessRuleViolation("booking.proposal_required", "Choose the proposal first")
        assignment = assignment_services.locked(booking.assignment.id)
        if not assignment.is_open:
            raise BusinessRuleViolation("attendance.assignment_closed")
        if booking.attended_at is None:
            booking.attended_at = timezone.now()
            booking.attendance_by = caller.user
            booking.minutes = slot_minutes(
                booking.slot.time_slot.start_time, booking.slot.time_slot.end_time
            )
        booking.save()
        if assignment.started_at is None:
            assignment.started_at = timezone.now()
            assignment.save(update_fields=["started_at", "updated_at"])
    else:
        if booking.attended_at is None:
            return booking
        if booking.assignment is not None:
            assignment = assignment_services.locked(booking.assignment.id)
            if not assignment.is_open:
                raise BusinessRuleViolation("attendance.assignment_closed")
        booking.attended_at = None
        booking.attendance_by = None
        booking.minutes = None
        booking.save()
        if (
            booking.assignment is not None
            and not Booking.objects.filter(
                assignment=booking.assignment, attended_at__isnull=False
            ).exists()
        ):
            Assignment.objects.filter(pk=booking.assignment.id).update(started_at=None)
    audit.record(
        "attendance.recorded" if present else "attendance.removed",
        actor_id=caller.user_id,
        target_type="booking",
        target_id=booking.id,
        metadata={"date": booking.date.isoformat()},
    )
    return booking


def proposal_options(booking: Booking) -> list[dict[str, object]]:
    """What the teacher can choose for a booking: the student's open proposals usable in the
    room first, then other available proposals of the room (incl. its àmbit's A la carta)."""
    slot = booking.slot
    if slot is None:
        return []
    condition = usable_in_space_condition(slot.space_id, slot.space.ambit_id)
    mine = list(
        Assignment.objects.filter(student_id=booking.student_id)
        .select_related("activity__ambit")
        .order_by("activity__title")
    )
    known = {a.activity_id for a in mine}
    options: list[dict[str, object]] = [
        {
            "assignment_id": a.id,
            "activity_id": a.activity_id,
            "title": a.activity.title,
            "ambit": a.activity.ambit.name,
            "is_a_la_carta": a.activity.is_a_la_carta,
        }
        for a in mine
        if a.is_open and proposal_usable_in_slot(a.activity, slot)
    ]
    available = (
        Activity.objects.filter(condition, academic_year_id=slot.academic_year_id)
        .filter(status__in=Activity.ASSIGNABLE_STATUSES)
        .exclude(pk__in=known)
        .select_related("ambit")
        .order_by("-is_a_la_carta", "title")
    )
    options.extend(
        {
            "assignment_id": None,
            "activity_id": a.id,
            "title": a.title,
            "ambit": a.ambit.name,
            "is_a_la_carta": a.is_a_la_carta,
        }
        for a in available
    )
    return options


def own_slots_condition(user_id: uuid.UUID) -> Q:
    """Weekly slots the user teaches, or substitutes on some date."""
    return Q(teacher_id=user_id) | Q(
        pk__in=SlotOverride.objects.filter(substitute_id=user_id).values("slot_id")
    )


def visible_slots_condition(caller: Principal) -> Q | None:
    """Weekly slots whose occurrences the caller sees (``None`` = all)."""
    scopes = caller.scopes("schedule.view")
    if Scope.ALL in scopes:
        return None
    condition = Q(pk__in=[])
    if Scope.TAUGHT in scopes:
        condition |= Q(teacher_id=caller.user_id) | Q(
            pk__in=SlotOverride.objects.filter(substitute_id=caller.user_id).values("slot_id")
        )
    return condition
