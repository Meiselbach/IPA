from __future__ import annotations

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from ipa.core.models import SchoolScopedModel


class Space(SchoolScopedModel):
    """Room where IPA activities take place."""

    name = models.CharField(max_length=100)
    ambit = models.ForeignKey(
        "schools.Ambit", on_delete=models.SET_NULL, null=True, blank=True, related_name="spaces"
    )
    kind = models.CharField(max_length=40, blank=True, default="")
    capacity = models.PositiveIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(1000)]
    )
    location = models.CharField(max_length=100, blank=True, default="")
    is_available = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)
    teachers = models.ManyToManyField(
        settings.AUTH_USER_MODEL, through="spaces.SpaceTeacher", related_name="+"
    )

    class Meta:
        db_table = "ipa_space"
        ordering = ["position", "name"]
        constraints = [
            models.UniqueConstraint(fields=["school", "name"], name="space_unique_name"),
            models.CheckConstraint(condition=models.Q(capacity__gte=1), name="space_capacity_pos"),
        ]

    def __str__(self) -> str:
        return self.name


class SpaceTeacher(SchoolScopedModel):
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name="space_teachers")
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="assigned_spaces"
    )

    class Meta:
        db_table = "ipa_space_teacher"
        constraints = [
            models.UniqueConstraint(fields=["space", "teacher"], name="space_teacher_unique"),
        ]
