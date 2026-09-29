from __future__ import annotations

import datetime as dt
import uuid

from ninja import Schema
from pydantic import Field

from ipa.activities.schemas import AmbitRef
from ipa.core.schemas import PersonRef, Ref


class AssignmentStudentOut(Schema):
    id: uuid.UUID
    full_name: str
    groups: list[str]


class AssignmentActivityOut(Schema):
    id: uuid.UUID
    title: str
    status: str
    is_a_la_carta: bool
    ambit: AmbitRef
    space: Ref | None
    academic_year: Ref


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
    minutes: int
    planned_count: int


class AssignmentIn(Schema):
    student_id: uuid.UUID
    activity_id: uuid.UUID
    notes: str = Field("", max_length=2000)


class NotesIn(Schema):
    notes: str = Field(max_length=2000)
