from __future__ import annotations

from django.conf import settings
from django.db import models

from ipa.core.models import SchoolScopedModel


class AcademicYear(SchoolScopedModel):
    """School year (the reference called this "Course")."""

    name = models.CharField(max_length=40)
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        db_table = "ipa_academic_year"
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(fields=["school", "name"], name="academic_year_unique_name"),
            models.UniqueConstraint(
                fields=["school"],
                condition=models.Q(is_current=True),
                name="academic_year_single_current",
            ),
            models.CheckConstraint(
                condition=models.Q(end_date__gt=models.F("start_date")),
                name="academic_year_dates_ordered",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Term(SchoolScopedModel):
    """Trimester or other evaluation period, defined by dates (replaces the Easter rule)."""

    academic_year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE, related_name="terms")
    name = models.CharField(max_length=40)
    ordinal = models.PositiveSmallIntegerField()
    start_date = models.DateField()
    end_date = models.DateField()

    class Meta:
        db_table = "ipa_term"
        ordering = ["academic_year", "ordinal"]
        constraints = [
            models.UniqueConstraint(
                fields=["academic_year", "ordinal"], name="term_unique_ordinal"
            ),
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="term_dates_ordered",
            ),
        ]


class Group(SchoolScopedModel):
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="groups")
    name = models.CharField(max_length=60)
    # Course level ("1r ESO" … "4t ESO"): drives promotion and groups the student record.
    level = models.CharField(max_length=20, blank=True, default="")
    tutor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tutored_groups",
    )

    class Meta:
        db_table = "ipa_group"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["academic_year", "name"], name="group_unique_name"),
        ]

    def __str__(self) -> str:
        return self.name


class GroupMembership(SchoolScopedModel):
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="memberships")
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="group_memberships"
    )
    joined_on = models.DateField(null=True, blank=True)
    # Set when the student leaves the group (moved, withdrawn or promoted); history is kept.
    left_on = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "ipa_group_membership"
        constraints = [
            models.UniqueConstraint(fields=["group", "student"], name="group_membership_unique"),
        ]
