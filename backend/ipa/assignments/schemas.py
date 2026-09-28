from __future__ import annotations

import datetime as dt
import uuid

from ninja import Schema
from pydantic import Field

from ipa.activities.schemas import AmbitRef, TimeSlotRef
from ipa.core.schemas import PersonRef, Ref


class AssignmentStudentOut(Schema):
    id: uuid.UUID
    full_name: str
    groups: list[str]


class AssignmentActivityOut(Schema):
    id: uuid.UUID
    title: str
    status: str
    ambit: AmbitRef
    space: Ref | None
    academic_year: Ref


class PlacementOut(Schema):
    enrollment_id: uuid.UUID
    session_id: uuid.UUID
    weekday: int
    time_slot: TimeSlotRef
    space: Ref | None


class AssignmentOut(Schema):
    id: uuid.UUID
    status: str
    student: AssignmentStudentOut
    activity: AssignmentActivityOut
    assigned_by: PersonRef
    assigned_at: dt.datetime
    started_at: dt.datetime | None
    closed_at: dt.datetime | None
    notes: str | None
    class_count: int
    planned_count: int
    placements: list[PlacementOut]


class AssignmentIn(Schema):
    student_id: uuid.UUID
    activity_id: uuid.UUID
    notes: str = Field("", max_length=2000)


class NotesIn(Schema):
    notes: str = Field(max_length=2000)


class PlacementIn(Schema):
    assignment_id: uuid.UUID
    weekday: int = Field(ge=0, le=6)
    time_slot_id: uuid.UUID


class EnrollmentOut(Schema):
    id: uuid.UUID
    assignment_id: uuid.UUID
    session_id: uuid.UUID
    weekday: int
    time_slot_id: uuid.UUID


class AttendanceIn(Schema):
    present: bool


class WeekDayOut(Schema):
    weekday: int
    date: dt.date


class StudentPlacementOut(Schema):
    enrollment_id: uuid.UUID
    assignment_id: uuid.UUID
    weekday: int
    date: dt.date
    time_slot_id: uuid.UUID
    activity: AssignmentActivityOut
    space: Ref | None
    attended: bool


class OccupancyOut(Schema):
    activity_id: uuid.UUID
    weekday: int
    time_slot_id: uuid.UUID
    enrolled: int
    capacity: int | None


class StudentScheduleOut(Schema):
    week_start: dt.date
    days: list[WeekDayOut]
    time_slots: list[TimeSlotRef]
    placements: list[StudentPlacementOut]
    assignments: list[AssignmentOut]
    occupancy: list[OccupancyOut]


class BoardSpaceOut(Schema):
    id: uuid.UUID
    name: str
    position: int
    is_available: bool
    assigned_to_me: bool


class BoardSessionOut(Schema):
    id: uuid.UUID
    activity: AssignmentActivityOut
    weekday: int
    time_slot_id: uuid.UUID
    space: Ref | None
    status: str
    enrolled_count: int
    visible_count: int


class BoardOut(Schema):
    week_start: dt.date
    days: list[WeekDayOut]
    time_slots: list[TimeSlotRef]
    spaces: list[BoardSpaceOut]
    sessions: list[BoardSessionOut]


class RosterStudentOut(Schema):
    id: uuid.UUID
    full_name: str
    email: str
    groups: list[str]


class RosterEntryOut(Schema):
    enrollment_id: uuid.UUID
    student: RosterStudentOut
    assignment_id: uuid.UUID
    assignment_status: str
    class_attended: bool
    presence_checked: bool
    can_mark_attendance: bool
    can_check_presence: bool


class RosterOut(Schema):
    session_id: uuid.UUID
    activity: AssignmentActivityOut
    weekday: int
    date: dt.date
    time_slot: TimeSlotRef
    space: Ref | None
    entries: list[RosterEntryOut]
