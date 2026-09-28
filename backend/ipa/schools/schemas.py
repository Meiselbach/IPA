from __future__ import annotations

import datetime as dt
import uuid
from typing import Annotated
from zoneinfo import available_timezones

from ninja import Schema
from pydantic import Field, StringConstraints, field_validator, model_validator

Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Language = Annotated[str, StringConstraints(pattern=r"^(ca|es|en)$")]


class PublicSchoolOut(Schema):
    slug: str
    name: str
    primary_color: str
    default_language: str


class TimeSlotOut(Schema):
    id: uuid.UUID
    name: str
    start_time: dt.time
    end_time: dt.time
    is_active: bool


class TimeSlotIn(Schema):
    name: str = Field(min_length=1, max_length=60)
    start_time: dt.time
    end_time: dt.time
    is_active: bool = True

    @model_validator(mode="after")
    def _ordered(self) -> TimeSlotIn:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class TimeSlotPatch(Schema):
    name: str | None = Field(None, min_length=1, max_length=60)
    is_active: bool | None = None


class AmbitOut(Schema):
    id: uuid.UUID
    name: str
    color: str
    is_active: bool
    position: int


class AmbitIn(Schema):
    name: str = Field(min_length=1, max_length=100)
    color: Color = "#6366F1"
    is_active: bool = True
    position: int = Field(0, ge=0, le=1000)


class AmbitPatch(Schema):
    name: str | None = Field(None, min_length=1, max_length=100)
    color: Color | None = None
    is_active: bool | None = None
    position: int | None = Field(None, ge=0, le=1000)


class SchoolOut(Schema):
    id: uuid.UUID
    slug: str
    name: str
    timezone: str
    default_language: str
    teaching_weekdays: list[int]
    enforce_capacity: bool
    primary_color: str
    time_slots: list[TimeSlotOut]
    ambits: list[AmbitOut]


class SchoolPatch(Schema):
    name: str | None = Field(None, min_length=2, max_length=200)
    timezone: str | None = None
    default_language: Language | None = None
    teaching_weekdays: list[int] | None = Field(None, min_length=1, max_length=7)
    enforce_capacity: bool | None = None
    primary_color: Color | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, value: str | None) -> str | None:
        if value is not None and value not in available_timezones():
            raise ValueError("unknown time zone")
        return value

    @field_validator("teaching_weekdays")
    @classmethod
    def _weekdays(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return None
        if any(day < 0 or day > 6 for day in value):
            raise ValueError("weekdays must be between 0 (Monday) and 6 (Sunday)")
        return sorted(set(value))
