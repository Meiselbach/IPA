from __future__ import annotations

import datetime as dt
import uuid

from ninja import Schema
from pydantic import Field

from ipa.core.schemas import PersonRef, Ref


class AcademicYearOut(Schema):
    id: uuid.UUID
    name: str
    start_date: dt.date
    end_date: dt.date
    is_current: bool


class AcademicYearIn(Schema):
    name: str = Field(min_length=1, max_length=40)
    start_date: dt.date
    end_date: dt.date
    is_current: bool = False


class AcademicYearPatch(Schema):
    name: str | None = Field(None, min_length=1, max_length=40)
    start_date: dt.date | None = None
    end_date: dt.date | None = None


class TermOut(Schema):
    id: uuid.UUID
    academic_year_id: uuid.UUID
    name: str
    ordinal: int
    start_date: dt.date
    end_date: dt.date


class TermIn(Schema):
    name: str = Field(min_length=1, max_length=40)
    ordinal: int = Field(ge=1, le=12)
    start_date: dt.date
    end_date: dt.date


class TermPatch(Schema):
    name: str | None = Field(None, min_length=1, max_length=40)
    start_date: dt.date | None = None
    end_date: dt.date | None = None


class GroupOut(Schema):
    id: uuid.UUID
    name: str
    level: str
    academic_year: Ref
    tutor: PersonRef | None
    student_count: int


class StudentRef(Schema):
    id: uuid.UUID
    full_name: str
    email: str
    idalu: str
    status: str
    joined_on: dt.date | None


class GroupDetailOut(GroupOut):
    students: list[StudentRef]


class GroupIn(Schema):
    name: str = Field(min_length=1, max_length=60)
    level: str = Field("", max_length=20)
    academic_year_id: uuid.UUID
    tutor_id: uuid.UUID | None = None


class GroupPatch(Schema):
    name: str | None = Field(None, min_length=1, max_length=60)
    level: str | None = Field(None, max_length=20)
    tutor_id: uuid.UUID | None = None
    clear_tutor: bool = False


class StudentIdsIn(Schema):
    student_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class StudentGroupOut(Schema):
    id: uuid.UUID
    name: str
    level: str
    academic_year_id: uuid.UUID
    tutor: PersonRef | None


class StudentOut(Schema):
    id: uuid.UUID
    full_name: str
    email: str
    idalu: str
    status: str
    # Current memberships only (students who left a group keep it as history).
    groups: list[StudentGroupOut]
    # True when the student belongs to a group the caller tutors (current academic year).
    is_tutee: bool


class StudentPatch(Schema):
    full_name: str | None = Field(None, min_length=2, max_length=200)
    idalu: str | None = Field(None, max_length=40)
    active: bool | None = None


class PromotionIn(Schema):
    name: str = Field(min_length=1, max_length=40)
    start_date: dt.date
    end_date: dt.date
    excluded_student_ids: list[uuid.UUID] = Field(default_factory=list, max_length=2000)
    tutor_by_group: dict[uuid.UUID, uuid.UUID] = Field(default_factory=dict)


class PromotionOut(Schema):
    academic_year: AcademicYearOut
    groups: list[GroupOut]
    promoted_students: int
    finished_students: int
    withdrawn_students: int
