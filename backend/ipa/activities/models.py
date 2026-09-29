from __future__ import annotations

from django.conf import settings
from django.db import models

from ipa.core.models import SchoolScopedModel


class Activity(SchoolScopedModel):
    """An IPA proposal.

    Lifecycle (reference `codex/upload-clean`): DRAFT → PROPOSED → IN_PROGRESS → COMPLETED.
    Only a teacher moves a proposal to IN_PROGRESS. Proposals can be assigned while PROPOSED
    or IN_PROGRESS. Each àmbit has one permanent "A la carta" proposal per academic year; it
    has no fixed room and can be chosen in any room of its àmbit.
    """

    class Status(models.TextChoices):
        DRAFT = "DRAFT"
        PROPOSED = "PROPOSED"
        IN_PROGRESS = "IN_PROGRESS"
        COMPLETED = "COMPLETED"

    ASSIGNABLE_STATUSES = (Status.PROPOSED, Status.IN_PROGRESS)

    title = models.CharField(max_length=160)
    description = models.TextField(blank=True, default="", max_length=4000)
    ambit = models.ForeignKey("schools.Ambit", on_delete=models.PROTECT, related_name="activities")
    academic_year = models.ForeignKey(
        "academics.AcademicYear", on_delete=models.PROTECT, related_name="activities"
    )
    space = models.ForeignKey(
        "spaces.Space", on_delete=models.PROTECT, null=True, blank=True, related_name="activities"
    )
    is_a_la_carta = models.BooleanField(default=False)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_activities"
    )
    proposed_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ipa_activity"
        ordering = ["title"]
        constraints = [
            models.CheckConstraint(
                # Finished proposals may have no room (history imported from spreadsheets).
                condition=models.Q(status__in=["DRAFT", "COMPLETED"])
                | models.Q(is_a_la_carta=True)
                | models.Q(space__isnull=False),
                name="activity_offered_has_space",
            ),
            models.UniqueConstraint(
                fields=["academic_year", "ambit"],
                condition=models.Q(is_a_la_carta=True),
                name="activity_one_a_la_carta_per_ambit",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    @property
    def is_assignable(self) -> bool:
        return self.status in self.ASSIGNABLE_STATUSES
