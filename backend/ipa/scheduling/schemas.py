from __future__ import annotations

import datetime as dt
import uuid

from ninja import Schema
from pydantic import Field

from ipa.activities.schemas import AmbitRef, TimeSlotRef
from ipa.core.schemas import PersonRef, Ref


class SpaceBrief(Schema):
    id: uuid.UUID
    name: str
    capacity: int
    location: str
    ambit: AmbitRef | None


class ProposalRef(Schema):
    assignment_id: uuid.UUID
    activity_id: uuid.UUID
    title: str
    ambit: str
    is_a_la_carta: bool
    status: str


class MyBookingOut(Schema):
    id: uuid.UUID
    attended: bool
    proposal: ProposalRef | None


class OccurrenceOut(Schema):
    id: str
    slot_id: uuid.UUID
    date: dt.date
    weekday: int
    time_slot: TimeSlotRef
    space: SpaceBrief
    teacher: PersonRef
    original_teacher: PersonRef
    is_substitution: bool
    is_closed: bool
    closure_reason: str | None
    capacity: int
    occupancy: int
    occupancy_percent: int
    attended_count: int
    own_group_count: int
    is_past: bool
    can_open_roster: bool
    can_book: bool
    my_booking: MyBookingOut | None


class CalendarDayOut(Schema):
    date: dt.date
    weekday: int


class CalendarOut(Schema):
    start: dt.date
    end: dt.date
    today: dt.date
    days: list[CalendarDayOut]
    time_slots: list[TimeSlotRef]
    occurrences: list[OccurrenceOut]


class ProposalOptionOut(Schema):
    assignment_id: uuid.UUID | None
    activity_id: uuid.UUID
    title: str
    ambit: str
    is_a_la_carta: bool


class RosterStudentOut(Schema):
    id: uuid.UUID
    full_name: str
    idalu: str
    groups: list[str]


class RosterEntryOut(Schema):
    booking_id: uuid.UUID
    student: RosterStudentOut
    proposal: ProposalRef | None
    attended: bool
    is_own_group: bool
    can_mark: bool
    can_close: bool
    can_remove: bool
    options: list[ProposalOptionOut]


class RosterOut(Schema):
    slot_id: uuid.UUID
    date: dt.date
    time_slot: TimeSlotRef
    space: SpaceBrief
    teacher: PersonRef
    is_future: bool
    entries: list[RosterEntryOut]


class WeeklySlotOut(Schema):
    id: uuid.UUID
    academic_year: Ref
    weekday: int
    time_slot: TimeSlotRef
    space: Ref
    teacher: PersonRef
    is_active: bool
    booking_count: int


class WeeklySlotIn(Schema):
    academic_year_id: uuid.UUID
    weekday: int = Field(ge=0, le=6)
    time_slot_id: uuid.UUID
    space_id: uuid.UUID
    teacher_id: uuid.UUID


class WeeklySlotPatch(Schema):
    space_id: uuid.UUID | None = None
    teacher_id: uuid.UUID | None = None
    is_active: bool | None = None


class GenerateSlotsIn(Schema):
    academic_year_id: uuid.UUID


class GenerateSlotsOut(Schema):
    created: int


class ClosureIn(Schema):
    space_id: uuid.UUID
    date: dt.date
    time_slot_id: uuid.UUID
    reason: str = Field("", max_length=200)


class ClosureOut(Schema):
    id: uuid.UUID
    space: Ref
    date: dt.date
    time_slot: TimeSlotRef
    reason: str
    created_by: PersonRef | None
    cancelled_bookings: int = 0


class OverrideIn(Schema):
    slot_id: uuid.UUID
    date: dt.date
    is_cancelled: bool = False
    substitute_id: uuid.UUID | None = None
    reason: str = Field("", max_length=200)


class OverrideOut(Schema):
    id: uuid.UUID
    slot_id: uuid.UUID
    date: dt.date
    is_cancelled: bool
    substitute: PersonRef | None
    reason: str
    space: Ref
    affected_bookings: int = 0


class BookingIn(Schema):
    slot_id: uuid.UUID
    date: dt.date
    student_id: uuid.UUID | None = None
    assignment_id: uuid.UUID | None = None


class BookingProposalIn(Schema):
    assignment_id: uuid.UUID | None = None


class BookingOut(Schema):
    id: uuid.UUID
    slot_id: uuid.UUID
    date: dt.date
    student_id: uuid.UUID
    proposal: ProposalRef | None
    attended: bool


class AttendanceIn(Schema):
    present: bool
    assignment_id: uuid.UUID | None = None
    activity_id: uuid.UUID | None = None


class SpaceAccessIn(Schema):
    space_ids: list[uuid.UUID] = Field(max_length=100)


class SpaceAccessOut(Schema):
    student_id: uuid.UUID
    spaces: list[Ref]
