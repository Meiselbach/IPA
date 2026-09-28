from __future__ import annotations

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models

from ipa.core.models import SchoolScopedModel


class Activity(SchoolScopedModel):
    """An IPA proposal offered on the timetable."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT"
        PUBLISHED = "PUBLISHED"
        ARCHIVED = "ARCHIVED"

    title = models.CharField(max_length=160)
    description = models.TextField(blank=True, default="", max_length=4000)
    ambit = models.ForeignKey("schools.Ambit", on_delete=models.PROTECT, related_name="activities")
    academic_year = models.ForeignKey(
        "academics.AcademicYear", on_delete=models.PROTECT, related_name="activities"
    )
    space = models.ForeignKey(
        "spaces.Space", on_delete=models.PROTECT, null=True, blank=True, related_name="activities"
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_activities"
    )
    published_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ipa_activity"
        ordering = ["title"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(status="PUBLISHED") | models.Q(space__isnull=False),
                name="activity_published_has_space",
            ),
        ]

    def __str__(self) -> str:
        return self.title


class ActivitySession(SchoolScopedModel):
    """A weekly occurrence of an activity (weekday × time slot) in a space."""

    class Status(models.TextChoices):
        OPEN = "OPEN"
        CANCELLED = "CANCELLED"

    activity = models.ForeignKey(Activity, on_delete=models.CASCADE, related_name="sessions")
    weekday = models.PositiveSmallIntegerField(validators=[MaxValueValidator(6)])
    time_slot = models.ForeignKey(
        "schools.TimeSlot", on_delete=models.PROTECT, related_name="sessions"
    )
    space = models.ForeignKey(
        "spaces.Space", on_delete=models.PROTECT, null=True, blank=True, related_name="sessions"
    )
    instructor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="instructed_sessions",
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)

    class Meta:
        db_table = "ipa_activity_session"
        ordering = ["weekday", "time_slot__start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["activity", "weekday", "time_slot"], name="session_unique_slot"
            ),
            # Referenced by composite FKs from enrollments (keeps denormalised columns honest).
            models.UniqueConstraint(fields=["id", "activity"], name="session_id_activity_key"),
            models.UniqueConstraint(
                fields=["id", "weekday", "time_slot"], name="session_id_slot_key"
            ),
            models.CheckConstraint(condition=models.Q(weekday__lte=6), name="session_weekday"),
        ]
