from __future__ import annotations

from django.conf import settings
from django.db import models

from ipa.core.models import SchoolScopedModel


class Notification(SchoolScopedModel):
    """In-app notification. Stores a type + parameters; the frontend renders translated text."""

    class Type(models.TextChoices):
        ASSIGNMENT_CREATED = "ASSIGNMENT_CREATED"
        ASSIGNMENT_COMPLETED = "ASSIGNMENT_COMPLETED"
        ASSIGNMENT_INCOMPLETE = "ASSIGNMENT_INCOMPLETE"
        SCHEDULE_CANCELLED = "SCHEDULE_CANCELLED"
        TEACHER_SUBSTITUTION = "TEACHER_SUBSTITUTION"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    type = models.CharField(max_length=40, choices=Type.choices)
    params = models.JSONField(default=dict, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ipa_notification"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "read_at"])]
