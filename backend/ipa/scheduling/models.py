"""Room timetable and dated bookings (reference branch `codex/upload-clean`).

* :class:`WeeklySlot` – every week, a room is open for IPA at a time slot with a teacher.
* :class:`SlotOverride` – one date of a weekly slot is cancelled or taught by a substitute.
* :class:`SpaceClosure` – a room is closed on a date and time slot (maintenance, exams…).
* :class:`StudentSpaceAccess` – rooms a tutor opened to a student ("Assignar aula").
* :class:`Booking` – a student reserves a slot on one date; the proposal may be chosen later.
  The teacher marks attendance on the booking; attended bookings are the student's hours.
"""

from __future__ import annotations

import datetime as dt

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models

from ipa.core.models import SchoolScopedModel


class WeeklySlot(SchoolScopedModel):
    academic_year = models.ForeignKey(
        "academics.AcademicYear", on_delete=models.PROTECT, related_name="weekly_slots"
    )
    weekday = models.PositiveSmallIntegerField(validators=[MaxValueValidator(6)])
    time_slot = models.ForeignKey("schools.TimeSlot", on_delete=models.PROTECT, related_name="+")
    space = models.ForeignKey("spaces.Space", on_delete=models.PROTECT, related_name="weekly_slots")
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="weekly_slots"
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "ipa_weekly_slot"
        ordering = ["weekday", "time_slot__start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["academic_year", "weekday", "time_slot", "space"],
                name="weekly_slot_unique_room_time",
            ),
            # Referenced by bookings: the booking's time slot must be the slot's time slot.
            models.UniqueConstraint(fields=["id", "time_slot"], name="weekly_slot_id_time_key"),
            models.CheckConstraint(condition=models.Q(weekday__lte=6), name="weekly_slot_weekday"),
        ]


class SlotOverride(SchoolScopedModel):
    slot = models.ForeignKey(WeeklySlot, on_delete=models.CASCADE, related_name="overrides")
    date = models.DateField()
    is_cancelled = models.BooleanField(default=False)
    substitute = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="substitutions",
    )
    reason = models.CharField(max_length=200, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        db_table = "ipa_slot_override"
        constraints = [
            models.UniqueConstraint(fields=["slot", "date"], name="slot_override_unique_date"),
            models.CheckConstraint(
                condition=models.Q(is_cancelled=True) | models.Q(substitute__isnull=False),
                name="slot_override_has_effect",
            ),
        ]


class SpaceClosure(SchoolScopedModel):
    space = models.ForeignKey("spaces.Space", on_delete=models.CASCADE, related_name="closures")
    date = models.DateField()
    time_slot = models.ForeignKey("schools.TimeSlot", on_delete=models.PROTECT, related_name="+")
    reason = models.CharField(max_length=200, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        db_table = "ipa_space_closure"
        ordering = ["date"]
        constraints = [
            models.UniqueConstraint(
                fields=["space", "date", "time_slot"], name="space_closure_unique"
            ),
        ]


class StudentSpaceAccess(SchoolScopedModel):
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="space_access"
    )
    space = models.ForeignKey("spaces.Space", on_delete=models.CASCADE, related_name="+")
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    notes = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "ipa_student_space_access"
        constraints = [
            models.UniqueConstraint(fields=["student", "space"], name="space_access_unique"),
        ]


class Booking(SchoolScopedModel):
    """A student's reservation of a weekly slot on one date.

    ``assignment`` is empty while the proposal is still to be decided ("Pendent de concretar");
    the teacher picks it when taking attendance. Imported history rows have no slot.
    """

    class CancelReason(models.TextChoices):
        STUDENT = "STUDENT"
        STAFF = "STAFF"
        CLOSURE = "CLOSURE"
        SLOT_CANCELLED = "SLOT_CANCELLED"

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings"
    )
    slot = models.ForeignKey(
        WeeklySlot, on_delete=models.PROTECT, null=True, blank=True, related_name="bookings"
    )
    # Denormalised from the slot so the database enforces one booking per student and time.
    time_slot = models.ForeignKey(
        "schools.TimeSlot", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    date = models.DateField()
    assignment = models.ForeignKey(
        "assignments.Assignment",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="bookings",
    )
    booked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    attended_at = models.DateTimeField(null=True, blank=True)
    attendance_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    # Minutes credited to the student's record (slot length, or the imported value).
    minutes = models.PositiveSmallIntegerField(null=True, blank=True)
    imported = models.BooleanField(default=False)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    cancel_reason = models.CharField(
        max_length=20, choices=CancelReason.choices, blank=True, default=""
    )

    class Meta:
        db_table = "ipa_booking"
        ordering = ["date"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "date", "time_slot"],
                condition=models.Q(cancelled_at__isnull=True),
                name="booking_one_per_student_time",
            ),
            models.CheckConstraint(
                condition=models.Q(imported=True)
                | models.Q(slot__isnull=False, time_slot__isnull=False),
                name="booking_has_slot",
            ),
            models.CheckConstraint(
                condition=models.Q(attended_at__isnull=True) | models.Q(assignment__isnull=False),
                name="booking_attended_has_assignment",
            ),
            models.CheckConstraint(
                condition=models.Q(attended_at__isnull=True) | models.Q(cancelled_at__isnull=True),
                name="booking_attended_not_cancelled",
            ),
        ]

    @property
    def is_active(self) -> bool:
        return self.cancelled_at is None

    @property
    def is_attended(self) -> bool:
        return self.attended_at is not None


def slot_minutes(start: dt.time, end: dt.time) -> int:
    return max(0, (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute))
