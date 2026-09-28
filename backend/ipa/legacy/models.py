from __future__ import annotations

from django.db import models

from ipa.core.models import SchoolScopedModel


class LegacyIdMap(SchoolScopedModel):
    """Maps reference (Prisma) ids to new ids so the importer is idempotent and auditable."""

    legacy_table = models.CharField(max_length=40)
    legacy_id = models.CharField(max_length=64)
    new_id = models.UUIDField()

    class Meta:
        db_table = "ipa_legacy_id_map"
        constraints = [
            models.UniqueConstraint(
                fields=["school", "legacy_table", "legacy_id"], name="legacy_map_unique"
            )
        ]
