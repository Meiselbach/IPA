from __future__ import annotations

import datetime as dt
import uuid

from django.db.models import Count, Q, QuerySet
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Router, Status

from ipa.core.permissions import Perm
from ipa.core.schemas import ERRORS, OkOut
from ipa.core.security import principal, requires
from ipa.core.tenancy import require_school_id
from ipa.scheduling import selectors, services
from ipa.scheduling.models import (
    Booking,
    SlotOverride,
    SpaceClosure,
    StudentSpaceAccess,
    WeeklySlot,
)
from ipa.scheduling.schemas import (
    AttendanceIn,
    BookingIn,
    BookingOut,
    BookingProposalIn,
    CalendarOut,
    ClosureIn,
    ClosureOut,
    GenerateSlotsIn,
    GenerateSlotsOut,
    OverrideIn,
    OverrideOut,
    RosterOut,
    SpaceAccessIn,
    SpaceAccessOut,
    WeeklySlotIn,
    WeeklySlotOut,
    WeeklySlotPatch,
)
from ipa.schools.models import School

timetable_router = Router()
bookings_router = Router()
space_access_router = Router()

CALENDAR = (Perm.SCHEDULE_VIEW_TAUGHT, Perm.SCHEDULE_VIEW_ALL, Perm.BOOKINGS_OWN)
BOOK = (Perm.BOOKINGS_OWN, Perm.BOOKINGS_GROUP, Perm.BOOKINGS_ALL)


def _school() -> School:
    return School.objects.get(pk=require_school_id())


# ============================================================================ calendar


@timetable_router.get("/calendar", response={200: CalendarOut, **ERRORS})
@requires(*CALENDAR)
def calendar(
    request: HttpRequest, start: dt.date, end: dt.date, mine: bool = False
) -> dict[str, object]:
    return selectors.calendar(principal(request), school=_school(), start=start, end=end, mine=mine)


@timetable_router.get("/occurrences/{uuid:slot_id}/{date}", response={200: RosterOut, **ERRORS})
@requires(Perm.SCHEDULE_VIEW_TAUGHT, Perm.SCHEDULE_VIEW_ALL)
def roster(request: HttpRequest, slot_id: uuid.UUID, date: dt.date) -> dict[str, object]:
    return selectors.roster(principal(request), school=_school(), slot_id=slot_id, date=date)


# ============================================================================ weekly slots


def _slot_payload(slot: WeeklySlot) -> dict[str, object]:
    return {
        "id": slot.id,
        "academic_year": {"id": slot.academic_year.id, "name": slot.academic_year.name},
        "weekday": slot.weekday,
        "time_slot": selectors.time_slot_ref(slot.time_slot),
        "space": {"id": slot.space.id, "name": slot.space.name},
        "teacher": {"id": slot.teacher.id, "full_name": slot.teacher.full_name},
        "is_active": slot.is_active,
        "booking_count": getattr(slot, "booking_count", 0),
    }


def _slots_qs() -> QuerySet[WeeklySlot]:
    return WeeklySlot.objects.select_related(
        "academic_year", "time_slot", "space", "teacher"
    ).annotate(booking_count=Count("bookings", filter=Q(bookings__cancelled_at__isnull=True)))


@timetable_router.get("/slots", response={200: list[WeeklySlotOut], **ERRORS})
@requires(Perm.SCHEDULE_VIEW_ALL, Perm.TIMETABLE_MANAGE)
def list_slots(request: HttpRequest, academic_year_id: uuid.UUID) -> list[dict[str, object]]:
    qs = _slots_qs().filter(academic_year_id=academic_year_id)
    return [
        _slot_payload(s)
        for s in qs.order_by("weekday", "time_slot__start_time", "space__position", "space__name")
    ]


@timetable_router.post("/slots", response={201: WeeklySlotOut, **ERRORS})
@requires(Perm.TIMETABLE_MANAGE)
def create_slot(request: HttpRequest, payload: WeeklySlotIn) -> Status:
    slot = services.create_slot(payload.dict(), actor=principal(request).user)
    return Status(201, _slot_payload(_slots_qs().get(pk=slot.pk)))


@timetable_router.patch("/slots/{uuid:slot_id}", response={200: WeeklySlotOut, **ERRORS})
@requires(Perm.TIMETABLE_MANAGE)
def update_slot(request: HttpRequest, slot_id: uuid.UUID, payload: WeeklySlotPatch) -> dict:
    slot = get_object_or_404(WeeklySlot, pk=slot_id)
    services.update_slot(slot, payload.dict(exclude_unset=True), actor=principal(request).user)
    return _slot_payload(_slots_qs().get(pk=slot_id))


@timetable_router.delete("/slots/{uuid:slot_id}", response={200: OkOut, **ERRORS})
@requires(Perm.TIMETABLE_MANAGE)
def delete_slot(request: HttpRequest, slot_id: uuid.UUID) -> OkOut:
    services.delete_slot(get_object_or_404(WeeklySlot, pk=slot_id), actor=principal(request).user)
    return OkOut()


@timetable_router.post("/slots/generate", response={200: GenerateSlotsOut, **ERRORS})
@requires(Perm.TIMETABLE_MANAGE)
def generate_slots(request: HttpRequest, payload: GenerateSlotsIn) -> dict[str, int]:
    from ipa.academics.models import AcademicYear

    year = get_object_or_404(AcademicYear, pk=payload.academic_year_id)
    created = services.generate_default_slots(year, school=_school(), actor=principal(request).user)
    return {"created": created}


# ============================================================================ closures


def _closure_payload(closure: SpaceClosure, cancelled: int = 0) -> dict[str, object]:
    return {
        "id": closure.id,
        "space": {"id": closure.space.id, "name": closure.space.name},
        "date": closure.date,
        "time_slot": selectors.time_slot_ref(closure.time_slot),
        "reason": closure.reason,
        "created_by": selectors.person(closure.created_by),
        "cancelled_bookings": cancelled,
    }


@timetable_router.get("/closures", response={200: list[ClosureOut], **ERRORS})
@requires(*CALENDAR)
def list_closures(request: HttpRequest, start: dt.date, end: dt.date) -> list[dict[str, object]]:
    qs = SpaceClosure.objects.filter(date__range=(start, end)).select_related(
        "space", "time_slot", "created_by"
    )
    return [_closure_payload(c) for c in qs.order_by("date", "space__name")[:500]]


@timetable_router.post("/closures", response={201: ClosureOut, **ERRORS})
@requires(Perm.TIMETABLE_MANAGE)
def create_closure(request: HttpRequest, payload: ClosureIn) -> Status:
    closure, cancelled = services.create_closure(**payload.dict(), actor=principal(request).user)
    return Status(201, _closure_payload(closure, cancelled))


@timetable_router.delete("/closures/{uuid:closure_id}", response={200: OkOut, **ERRORS})
@requires(Perm.TIMETABLE_MANAGE)
def delete_closure(request: HttpRequest, closure_id: uuid.UUID) -> OkOut:
    services.delete_closure(
        get_object_or_404(SpaceClosure, pk=closure_id), actor=principal(request).user
    )
    return OkOut()


# ============================================================================ overrides


def _override_payload(override: SlotOverride, affected: int = 0) -> dict[str, object]:
    return {
        "id": override.id,
        "slot_id": override.slot_id,
        "date": override.date,
        "is_cancelled": override.is_cancelled,
        "substitute": selectors.person(override.substitute),
        "reason": override.reason,
        "space": {"id": override.slot.space.id, "name": override.slot.space.name},
        "affected_bookings": affected,
    }


@timetable_router.get("/overrides", response={200: list[OverrideOut], **ERRORS})
@requires(Perm.SCHEDULE_VIEW_ALL, Perm.TIMETABLE_MANAGE)
def list_overrides(request: HttpRequest, start: dt.date, end: dt.date) -> list[dict[str, object]]:
    qs = SlotOverride.objects.filter(date__range=(start, end)).select_related(
        "slot__space", "substitute"
    )
    return [_override_payload(o) for o in qs.order_by("date")[:500]]


@timetable_router.put("/overrides", response={200: OverrideOut, **ERRORS})
@requires(Perm.TIMETABLE_MANAGE)
def set_override(request: HttpRequest, payload: OverrideIn) -> dict[str, object]:
    slot = get_object_or_404(WeeklySlot.objects.select_related("space"), pk=payload.slot_id)
    override, affected = services.set_override(
        slot=slot,
        date=payload.date,
        is_cancelled=payload.is_cancelled,
        substitute_id=payload.substitute_id,
        reason=payload.reason,
        actor=principal(request).user,
    )
    return _override_payload(override, affected)


@timetable_router.delete("/overrides/{uuid:override_id}", response={200: OkOut, **ERRORS})
@requires(Perm.TIMETABLE_MANAGE)
def delete_override(request: HttpRequest, override_id: uuid.UUID) -> OkOut:
    services.delete_override(
        get_object_or_404(SlotOverride, pk=override_id), actor=principal(request).user
    )
    return OkOut()


# ============================================================================ bookings


def _booking_payload(booking: Booking) -> dict[str, object]:
    booking = Booking.objects.select_related("assignment__activity__ambit").get(pk=booking.pk)
    return {
        "id": booking.id,
        "slot_id": booking.slot_id,
        "date": booking.date,
        "student_id": booking.student_id,
        "proposal": selectors.proposal_ref(booking.assignment),
        "attended": booking.attended_at is not None,
    }


@bookings_router.post("", response={201: BookingOut, **ERRORS})
@requires(*BOOK)
def create_booking(request: HttpRequest, payload: BookingIn) -> Status:
    booking = services.create_booking(principal(request), school=_school(), **payload.dict())
    return Status(201, _booking_payload(booking))


@bookings_router.patch("/{uuid:booking_id}", response={200: BookingOut, **ERRORS})
@requires(*BOOK)
def set_proposal(request: HttpRequest, booking_id: uuid.UUID, payload: BookingProposalIn) -> dict:
    booking = services.set_booking_assignment(
        principal(request), booking_id=booking_id, assignment_id=payload.assignment_id
    )
    return _booking_payload(booking)


@bookings_router.delete("/{uuid:booking_id}", response={200: OkOut, **ERRORS})
@requires(*BOOK, Perm.ATTENDANCE_MARK_TAUGHT)
def cancel_booking(request: HttpRequest, booking_id: uuid.UUID) -> OkOut:
    services.cancel_booking(principal(request), school=_school(), booking_id=booking_id)
    return OkOut()


@bookings_router.put("/{uuid:booking_id}/attendance", response={200: BookingOut, **ERRORS})
@requires(Perm.ATTENDANCE_MARK_TAUGHT, Perm.ATTENDANCE_MARK_ALL)
def set_attendance(request: HttpRequest, booking_id: uuid.UUID, payload: AttendanceIn) -> dict:
    booking = services.set_attendance(
        principal(request), school=_school(), booking_id=booking_id, **payload.dict()
    )
    return _booking_payload(booking)


# ============================================================================ room access


def _access_payload(student_id: uuid.UUID) -> dict[str, object]:
    rows = StudentSpaceAccess.objects.filter(student_id=student_id).select_related("space")
    return {
        "student_id": student_id,
        "spaces": [{"id": r.space.id, "name": r.space.name} for r in rows.order_by("space__name")],
    }


@space_access_router.get("/{uuid:student_id}", response={200: SpaceAccessOut, **ERRORS})
@requires(Perm.SPACE_ACCESS_GROUP, Perm.SPACE_ACCESS_ALL, Perm.BOOKINGS_OWN)
def get_space_access(request: HttpRequest, student_id: uuid.UUID) -> dict[str, object]:
    caller = principal(request)
    if not (caller.scopes("space_access.manage") or student_id == caller.user_id):
        from ipa.core.errors import NotFound

        raise NotFound("student.not_found")
    if caller.scopes("space_access.manage"):
        services._require_student_scope(caller, "space_access.manage", student_id)
    return _access_payload(student_id)


@space_access_router.put("/{uuid:student_id}", response={200: SpaceAccessOut, **ERRORS})
@requires(Perm.SPACE_ACCESS_GROUP, Perm.SPACE_ACCESS_ALL)
def set_space_access(request: HttpRequest, student_id: uuid.UUID, payload: SpaceAccessIn) -> dict:
    services.set_space_access(
        principal(request), student_id=student_id, space_ids=payload.space_ids
    )
    return _access_payload(student_id)
