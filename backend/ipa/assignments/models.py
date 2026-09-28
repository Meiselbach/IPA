from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

from ipa.core.models import SchoolScopedModel


class Assignment(SchoolScopedModel):
    """An activity assigned to a student (the reference "IpaAssignment")."""

    class Status(models.TextChoices):
        ASSIGNED = "ASSIGNED"
        IN_PROGRESS = "IN_PROGRESS"
        COMPLETED = "COMPLETED"
        INCOMPLETE = "INCOMPLETE"

    OPEN_STATUSES = (Status.ASSIGNED, Status.IN_PROGRESS)
    CLOSED_STATUSES = (Status.COMPLETED, Status.INCOMPLETE)

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assignments"
    )
    activity = models.ForeignKey(
        "activities.Activity", on_delete=models.PROTECT, related_name="assignments"
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ASSIGNED)
    assigned_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    # Pedagogical observations. The UI warns not to record health or other sensitive data.
    notes = models.TextField(blank=True, default="", max_length=2000)

    class Meta:
        db_table = "ipa_assignment"
        ordering = ["-assigned_at"]
        constraints = [
            models.UniqueConstraint(fields=["student", "activity"], name="assignment_unique"),
            models.UniqueConstraint(fields=["id", "student"], name="assignment_id_student_key"),
            models.UniqueConstraint(fields=["id", "activity"], name="assignment_id_activity_key"),
            models.CheckConstraint(
                condition=(
                    models.Q(status__in=["COMPLETED", "INCOMPLETE"], closed_at__isnull=False)
                    | models.Q(status__in=["ASSIGNED", "IN_PROGRESS"], closed_at__isnull=True)
                ),
                name="assignment_closed_at_matches_status",
            ),
        ]

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN_STATUSES


class AssignmentEvent(SchoolScopedModel):
    """Status history (replaces status hints written into free-text notes)."""

    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="events")

    class Reason(models.TextChoices):
        CREATED = "CREATED"
        MANUAL = "MANUAL"
        ATTENDANCE = "ATTENDANCE"
        ATTENDANCE_UNDONE = "ATTENDANCE_UNDONE"
        IMPORTED = "IMPORTED"

    from_status = models.CharField(max_length=16, blank=True, default="")
    to_status = models.CharField(max_length=16)
    reason = models.CharField(max_length=20, choices=Reason.choices, default=Reason.MANUAL)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        db_table = "ipa_assignment_event"
        ordering = ["created_at"]


class Enrollment(SchoolScopedModel):
    """A weekly placement of an assignment into a session (weekday × time slot).

    Removing a placement keeps the row (``removed_at``) so attendance history survives.
    ``student``, ``activity``, ``weekday`` and ``time_slot`` are denormalised so that the
    database itself enforces "one placement per student per weekday and slot"; composite
    foreign keys (see migrations) keep those copies consistent with the parent rows.
    """

    assignment = models.ForeignKey(Assignment, on_delete=models.PROTECT, related_name="enrollments")
    session = models.ForeignKey(
        "activities.ActivitySession", on_delete=models.PROTECT, related_name="enrollments"
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="enrollments"
    )
    activity = models.ForeignKey("activities.Activity", on_delete=models.PROTECT, related_name="+")
    weekday = models.PositiveSmallIntegerField()
    time_slot = models.ForeignKey("schools.TimeSlot", on_delete=models.PROTECT, related_name="+")
    enrolled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        db_table = "ipa_enrollment"
        constraints = [
            models.UniqueConstraint(
                fields=["student", "weekday", "time_slot"],
                condition=models.Q(removed_at__isnull=True),
                name="enrollment_one_per_student_slot",
            ),
            models.UniqueConstraint(
                fields=["assignment", "session"],
                condition=models.Q(removed_at__isnull=True),
                name="enrollment_unique_active_placement",
            ),
        ]

    @property
    def is_active(self) -> bool:
        return self.removed_at is None


class Attendance(SchoolScopedModel):
    """Attendance on a concrete date.

    ``CLASS`` records come from the teacher and count as classes done; ``PRESENCE`` records
    are tutor presence checks and do not change counters (reference behaviour).
    """

    class Kind(models.TextChoices):
        CLASS = "CLASS"
        PRESENCE = "PRESENCE"

    enrollment = models.ForeignKey(Enrollment, on_delete=models.PROTECT, related_name="attendance")
    date = models.DateField()
    kind = models.CharField(max_length=10, choices=Kind.choices)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        db_table = "ipa_attendance"
        ordering = ["date"]
        constraints = [
            models.UniqueConstraint(
                fields=["enrollment", "date", "kind"], name="attendance_unique_per_day"
            ),
        ]
