from __future__ import annotations

import datetime as dt
import uuid
from typing import Literal

from ninja import Schema
from pydantic import Field

from ipa.core.schemas import PersonRef, Ref


class AmbitRef(Schema):
    id: uuid.UUID
    name: str
    color: str


class ActivityOut(Schema):
    id: uuid.UUID
    title: str
    description: str
    ambit: AmbitRef
    academic_year: Ref
    space: Ref | None
    is_a_la_carta: bool
    status: str
    created_by: PersonRef
    proposed_at: dt.datetime | None
    started_at: dt.datetime | None
    completed_at: dt.datetime | None
    assignment_count: int
    can_manage: bool
    can_start: bool


class ActivityIn(Schema):
    title: str = Field(min_length=2, max_length=160)
    description: str = Field("", max_length=4000)
    ambit_id: uuid.UUID
    academic_year_id: uuid.UUID
    space_id: uuid.UUID | None = None


class ActivityPatch(Schema):
    title: str | None = Field(None, min_length=2, max_length=160)
    description: str | None = Field(None, max_length=4000)
    ambit_id: uuid.UUID | None = None
    academic_year_id: uuid.UUID | None = None
    space_id: uuid.UUID | None = None


class ActivityStatusIn(Schema):
    status: Literal["PROPOSED", "IN_PROGRESS", "COMPLETED"]


class TimeSlotRef(Schema):
    id: uuid.UUID
    name: str
    start_time: dt.time
    end_time: dt.time
