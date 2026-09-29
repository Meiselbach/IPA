"""Read models for the room timetable: weekly calendar and per-date rosters."""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from typing import Any

from django.db.models import Prefetch

from ipa.academics.models import GroupMembership
from ipa.academics.selectors import tutored_student_ids
from ipa.core.errors import BusinessRuleViolation, NotFound
from ipa.core.permissions import Perm, Scope
from ipa.core.security import Principal
from ipa.scheduling import services
from ipa.scheduling.models import Booking, SlotOverride, SpaceClosure, WeeklySlot
from ipa.schools.models import School, TimeSlot

MAX_RANGE_DAYS = 42


def time_slot_ref(slot: TimeSlot) -> dict[str, object]:
    return {
        "id": slot.id,
        "name": slot.name,
        "start_time": slot.start_time,
        "end_time": slot.end_time,
    }


def person(user: object | None) -> dict[str, object] | None:
    if user is None:
        return None
    return {"id": user.id, "full_name": user.full_name}  # type: ignore[attr-defined]


def space_ref(space: object) -> dict[str, object]:
    s = space
    ambit = s.ambit  # type: ignore[attr-defined]
    return {
        "id": s.id,  # type: ignore[attr-defined]
        "name": s.name,  # type: ignore[attr-defined]
        "capacity": s.capacity,  # type: ignore[attr-defined]
        "location": s.location,  # type: ignore[attr-defined]
        "ambit": {"id": ambit.id, "name": ambit.name, "color": ambit.color} if ambit else None,
    }


def proposal_ref(assignment: object | None) -> dict[str, object] | None:
    if assignment is None:
        return None
    a = assignment
    activity = a.activity  # type: ignore[attr-defined]
    return {
        "assignment_id": a.id,  # type: ignore[attr-defined]
        "activity_id": activity.id,
        "title": activity.title,
        "ambit": activity.ambit.name,
        "is_a_la_carta": activity.is_a_la_carta,
        "status": a.status,  # type: ignore[attr-defined]
    }


def _student_mode(caller: Principal) -> bool:
    return caller.has(Perm.BOOKINGS_OWN) and not caller.scopes("schedule.view")


def calendar(  # noqa: PLR0912, PLR0915 - one pass building every occurrence
    caller: Principal, *, school: School, start: dt.date, end: dt.date, mine: bool = False
) -> dict[str, object]:
    """Occurrences of the week; ``mine`` keeps only the caller's own slots (as teacher or as
    the date's substitute), e.g. the teaching screen of someone who is also a tutor."""
    if end < start or (end - start).days > MAX_RANGE_DAYS:
        raise BusinessRuleViolation("calendar.invalid_range")
    today = services.school_today(school)
    dates = [
        start + dt.timedelta(days=i)
        for i in range((end - start).days + 1)
        if (start + dt.timedelta(days=i)).weekday() in school.teaching_weekdays
    ]
    slots_qs = WeeklySlot.objects.filter(
        is_active=True, academic_year__start_date__lte=end, academic_year__end_date__gte=start
    ).select_related("space__ambit", "time_slot", "teacher", "academic_year")
    student_mode = _student_mode(caller)
    if student_mode:
        slots_qs = slots_qs.filter(academic_year_id__in=services.student_year_ids(caller.user_id))
        allowed = services.accessible_space_ids(caller.user_id)
        if allowed is not None:
            slots_qs = slots_qs.filter(space_id__in=allowed)
    else:
        condition = services.visible_slots_condition(caller)
        if condition is not None:
            slots_qs = slots_qs.filter(condition)
        if mine:
            slots_qs = slots_qs.filter(services.own_slots_condition(caller.user_id))
    slots = list(slots_qs.order_by("time_slot__start_time", "space__position", "space__name"))
    slot_ids = [s.id for s in slots]

    overrides = {
        (o.slot_id, o.date): o
        for o in SlotOverride.objects.filter(
            slot_id__in=slot_ids, date__range=(start, end)
        ).select_related("substitute")
    }
    closures = {
        (c.space_id, c.date, c.time_slot_id): c
        for c in SpaceClosure.objects.filter(date__range=(start, end))
    }
    bookings = list(
        Booking.objects.filter(
            slot_id__in=slot_ids, date__range=(start, end), cancelled_at__isnull=True
        ).select_related("assignment__activity__ambit")
    )
    booked: dict[tuple[Any, dt.date], int] = defaultdict(int)
    attended: dict[tuple[Any, dt.date], int] = defaultdict(int)
    own_group: dict[tuple[Any, dt.date], int] = defaultdict(int)
    my_bookings: dict[tuple[Any, dt.date], Booking] = {}
    my_times: set[tuple[dt.date, uuid.UUID]] = set()
    tutees = set(tutored_student_ids(caller.user_id).values_list("student_id", flat=True))
    for b in bookings:
        key = (b.slot_id, b.date)
        booked[key] += 1
        attended[key] += int(b.attended_at is not None)
        own_group[key] += int(b.student_id in tutees)
        if b.student_id == caller.user_id:
            my_bookings[key] = b
            my_times.add((b.date, b.time_slot_id))  # type: ignore[arg-type]
    if student_mode:
        # Bookings in rooms the student can no longer see still block that time.
        my_times |= set(
            Booking.objects.filter(
                student_id=caller.user_id, date__range=(start, end), cancelled_at__isnull=True
            ).values_list("date", "time_slot_id")
        )
    view_all = Scope.ALL in caller.scopes("schedule.view")
    occurrences = []
    for date in dates:
        for slot in slots:
            if slot.weekday != date.weekday() or not (
                slot.academic_year.start_date <= date <= slot.academic_year.end_date
            ):
                continue
            override = overrides.get((slot.id, date))
            teacher = override.substitute if override and override.substitute else slot.teacher
            if (
                not student_mode
                and (not view_all or mine)
                and caller.user_id not in (teacher.id, slot.teacher_id)
            ):
                continue
            closure = closures.get((slot.space_id, date, slot.time_slot_id))
            is_closed = bool(closure) or bool(override and override.is_cancelled)
            key = (slot.id, date)
            count = booked[key]
            capacity = slot.space.capacity
            my_booking = my_bookings.get(key)
            occurrences.append(
                {
                    "id": f"{slot.id}:{date.isoformat()}",
                    "slot_id": slot.id,
                    "date": date,
                    "weekday": slot.weekday,
                    "time_slot": time_slot_ref(slot.time_slot),
                    "space": space_ref(slot.space),
                    "teacher": person(teacher),
                    "original_teacher": person(slot.teacher),
                    "is_substitution": bool(override and override.substitute_id),
                    "is_closed": is_closed,
                    "closure_reason": (closure.reason if closure else None)
                    or (override.reason if override else None)
                    or None,
                    "capacity": capacity,
                    "occupancy": count,
                    "occupancy_percent": round(count * 100 / capacity) if capacity else 0,
                    "attended_count": attended[key],
                    "own_group_count": own_group[key],
                    "is_past": date < today,
                    "can_open_roster": view_all or teacher.id == caller.user_id,
                    "can_book": student_mode
                    and date >= today
                    and not is_closed
                    and count < capacity
                    and (date, slot.time_slot_id) not in my_times,
                    "my_booking": {
                        "id": my_booking.id,
                        "attended": my_booking.attended_at is not None,
                        "proposal": proposal_ref(my_booking.assignment),
                    }
                    if my_booking
                    else None,
                }
            )
    return {
        "start": start,
        "end": end,
        "today": today,
        "days": [{"date": d, "weekday": d.weekday()} for d in dates],
        "time_slots": [time_slot_ref(t) for t in TimeSlot.objects.filter(is_active=True)],
        "occurrences": occurrences,
    }


def roster(
    caller: Principal, *, school: School, slot_id: uuid.UUID, date: dt.date
) -> dict[str, object]:
    slot = (
        WeeklySlot.objects.select_related("space__ambit", "time_slot", "teacher", "academic_year")
        .filter(pk=slot_id)
        .first()
    )
    if slot is None or slot.weekday != date.weekday():
        raise NotFound("weekly_slot.not_found")
    teacher_id = services.effective_teacher_id(slot, date)
    view_all = Scope.ALL in caller.scopes("schedule.view")
    is_teacher = Scope.TAUGHT in caller.scopes("schedule.view") and teacher_id == caller.user_id
    if not (view_all or is_teacher):
        raise NotFound("weekly_slot.not_found")
    today = services.school_today(school)
    bookings = (
        Booking.objects.filter(slot=slot, date=date, cancelled_at__isnull=True)
        .select_related("student", "assignment__activity__ambit")
        .prefetch_related(
            Prefetch(
                "student__group_memberships",
                queryset=GroupMembership.objects.select_related("group").filter(
                    group__academic_year_id=slot.academic_year_id, left_on__isnull=True
                ),
                to_attr="year_memberships",
            )
        )
        .order_by("student__full_name")
    )
    tutees = set(tutored_student_ids(caller.user_id).values_list("student_id", flat=True))
    may_mark = Scope.ALL in caller.scopes("attendance.mark") or (
        Scope.TAUGHT in caller.scopes("attendance.mark") and teacher_id == caller.user_id
    )
    staff_remove = Scope.ALL in caller.scopes("bookings.manage") or may_mark
    override = (
        SlotOverride.objects.filter(slot=slot, date=date).select_related("substitute").first()
    )
    entries = []
    for b in bookings:
        open_proposal = b.assignment is None or b.assignment.is_open
        can_mark = may_mark and date <= today and open_proposal
        entries.append(
            {
                "booking_id": b.id,
                "student": {
                    "id": b.student.id,
                    "full_name": b.student.full_name,
                    "idalu": b.student.idalu,
                    "groups": [m.group.name for m in getattr(b.student, "year_memberships", [])],
                },
                "proposal": proposal_ref(b.assignment),
                "attended": b.attended_at is not None,
                "is_own_group": b.student_id in tutees,
                "can_mark": can_mark,
                "can_close": may_mark and b.assignment is not None and b.assignment.is_open,
                "can_remove": staff_remove and b.attended_at is None,
                "options": services.proposal_options(b)
                if can_mark and b.assignment is None
                else [],
            }
        )
    from ipa.audit import services as audit

    audit.record(
        "roster.viewed",
        actor_id=caller.user_id,
        target_type="weekly_slot",
        target_id=slot.id,
        metadata={"date": date.isoformat()},
    )
    return {
        "slot_id": slot.id,
        "date": date,
        "time_slot": time_slot_ref(slot.time_slot),
        "space": space_ref(slot.space),
        "teacher": person(
            override.substitute if override and override.substitute else slot.teacher
        ),
        "is_future": date > today,
        "entries": entries,
    }
