"""Shared model building blocks.

Every school-owned model inherits :class:`SchoolScopedModel`:

* ``school`` is set automatically from the active school context and can never be changed;
* the default manager filters by the active school (application-level isolation);
* migrations add Row-Level Security and composite foreign keys (database-level isolation,
  see ``ipa.core.sql``).
"""

from __future__ import annotations

import uuid
from typing import Any, TypeVar

from django.db import models
from django.utils import timezone

from ipa.core.tenancy import TenancyError, current_school_id


def new_uuid() -> uuid.UUID:
    """Time-ordered UUIDv7 primary keys (good index locality, not guessable in practice)."""
    return uuid.uuid7()


_M = TypeVar("_M", bound=models.Model)


class SchoolScopedQuerySet(models.QuerySet[_M]):
    def bulk_create(self, objs: Any, *args: Any, **kwargs: Any) -> list[Any]:
        """bulk_create bypasses ``save()``; enforce the same school rules here."""
        active = current_school_id()
        items = list(objs)
        for obj in items:
            if obj.school_id is None:
                if active is None:
                    raise TenancyError("bulk_create without a school context")
                obj.school_id = active
            elif active is not None and obj.school_id != active:
                raise TenancyError("bulk_create for another school")
        return super().bulk_create(items, *args, **kwargs)


class SchoolScopedManager(models.Manager[_M]):
    """Filters every query by the active school; refuses to run without one."""

    def get_queryset(self) -> models.QuerySet[_M]:
        school_id = current_school_id()
        if school_id is None:
            raise TenancyError(f"{self.model.__name__} queried without an active school context")
        return SchoolScopedQuerySet(self.model, using=self._db).filter(school_id=school_id)


class TimestampedModel(models.Model):
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class SchoolScopedModel(TimestampedModel):
    id = models.UUIDField(primary_key=True, default=new_uuid, editable=False)
    school = models.ForeignKey(
        "schools.School",
        on_delete=models.PROTECT,
        editable=False,
        related_name="+",
        db_index=True,
    )

    objects = SchoolScopedManager()
    # Explicit escape hatch for platform code running as the owner role (never in requests).
    unscoped = models.Manager()  # noqa: DJ012 - second manager, not a field

    class Meta:
        abstract = True
        base_manager_name = "unscoped"

    def save(self, *args: Any, **kwargs: Any) -> None:
        active = current_school_id()
        if getattr(self, "school_id", None) is None:
            if active is None:
                raise TenancyError(f"Cannot save {type(self).__name__} without a school context")
            self.school_id = active
        elif active is not None and self.school_id != active:
            raise TenancyError(f"Refusing to save {type(self).__name__} for another school")
        super().save(*args, **kwargs)


class ThrottleBucket(models.Model):
    """Failure counter for brute-force protection.

    ``key`` is an HMAC of (purpose, school, identifier): no email or IP is stored in clear.
    """

    key = models.CharField(max_length=64, primary_key=True)
    failures = models.PositiveIntegerField(default=0)
    window_started_at = models.DateTimeField()
    locked_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ipa_throttle_bucket"

    def __str__(self) -> str:
        return self.key[:12]
