from __future__ import annotations

from django.contrib.postgres.fields import ArrayField
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone as dj_timezone

from ipa.core.models import SchoolScopedModel, new_uuid

slug_validator = RegexValidator(r"^[a-z0-9](?:[a-z0-9-]{1,48}[a-z0-9])$", "Invalid school slug")
color_validator = RegexValidator(r"^#[0-9a-fA-F]{6}$", "Colour must be #RRGGBB")


def default_weekdays() -> list[int]:
    # Reference timetable: IPA runs Monday to Thursday.
    return [0, 1, 2, 3]


class School(models.Model):
    """A tenant. Readable by everyone (public branding); only its own admins may update it."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE"
        SUSPENDED = "SUSPENDED"

    id = models.UUIDField(primary_key=True, default=new_uuid, editable=False)
    slug = models.CharField(max_length=50, unique=True, validators=[slug_validator])
    name = models.CharField(max_length=200)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    timezone = models.CharField(max_length=64, default="Europe/Madrid")
    default_language = models.CharField(max_length=8, default="ca")
    # Weekdays on which the IPA timetable runs (0 = Monday … 6 = Sunday).
    teaching_weekdays = ArrayField(models.PositiveSmallIntegerField(), default=default_weekdays)
    # When true, a placement fails once a session reaches the space capacity.
    enforce_capacity = models.BooleanField(default=False)
    primary_color = models.CharField(max_length=7, default="#3EA18C", validators=[color_validator])
    created_at = models.DateTimeField(default=dj_timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ipa_school"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(teaching_weekdays__contained_by=[0, 1, 2, 3, 4, 5, 6]),
                name="school_weekdays_valid",
            )
        ]

    def __str__(self) -> str:
        return self.slug

    @property
    def is_active(self) -> bool:
        return self.status == self.Status.ACTIVE


class TimeSlot(SchoolScopedModel):
    """A daily IPA block (reference: 11:45–13:15). Schools can define several."""

    name = models.CharField(max_length=60)
    start_time = models.TimeField()
    end_time = models.TimeField()
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "ipa_time_slot"
        ordering = ["start_time"]
        constraints = [
            models.UniqueConstraint(fields=["school", "start_time"], name="time_slot_unique_start"),
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="time_slot_end_after_start",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.start_time:%H:%M}-{self.end_time:%H:%M}"


class Ambit(SchoolScopedModel):
    """Curricular area (àmbit) used to classify activities and spaces."""

    name = models.CharField(max_length=100)
    color = models.CharField(max_length=7, default="#6366F1", validators=[color_validator])
    is_active = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "ipa_ambit"
        ordering = ["position", "name"]
        constraints = [
            models.UniqueConstraint(fields=["school", "name"], name="ambit_unique_name"),
        ]

    def __str__(self) -> str:
        return self.name
