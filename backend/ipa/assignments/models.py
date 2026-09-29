from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

from ipa.core.models import SchoolScopedModel


class Assignment(SchoolScopedModel):
    """An activity assigned to a student (the reference "IpaAssignment").

    Assignments start "En curs"; ``started_at`` records the first attended session.
    """

    class Status(models.TextChoices):
        IN_PROGRESS = "IN_PROGRESS"  # "En curs"
        COMPLETED = "COMPLETED"  # "Finalitzada"
        INCOMPLETE = "INCOMPLETE"  # "Tancada"

    OPEN_STATUSES = (Status.IN_PROGRESS,)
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
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.IN_PROGRESS)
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
                    | models.Q(status="IN_PROGRESS", closed_at__isnull=True)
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
