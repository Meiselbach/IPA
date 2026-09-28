from __future__ import annotations

from django.db import models
from django.utils import timezone

from ipa.core.models import new_uuid


class AuditEvent(models.Model):
    """Append-only audit record.

    The application role may INSERT and SELECT (own school only, via RLS) but has no
    UPDATE/DELETE privilege, and a trigger rejects modifications for every role.
    ``metadata`` must never contain passwords, tokens or free-text notes.
    """

    id = models.UUIDField(primary_key=True, default=new_uuid, editable=False)
    # Nullable: platform-level events (e.g. login attempt for an unknown school).
    school = models.ForeignKey(
        "schools.School", on_delete=models.PROTECT, null=True, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    action = models.CharField(max_length=80, db_index=True)
    outcome = models.CharField(max_length=16, default="success")
    actor_id = models.UUIDField(null=True, blank=True, db_index=True)
    target_type = models.CharField(max_length=60, blank=True, default="")
    target_id = models.CharField(max_length=64, blank=True, default="", db_index=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=200, blank=True, default="")
    request_id = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        db_table = "ipa_audit_event"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.action} ({self.outcome})"
