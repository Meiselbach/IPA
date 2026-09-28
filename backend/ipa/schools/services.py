from __future__ import annotations

import datetime as dt
from typing import Any

from django.db import transaction
from django.db.models import ProtectedError

from ipa.audit import services as audit
from ipa.core.errors import Conflict
from ipa.core.tenancy import school_context
from ipa.schools.models import Ambit, School, TimeSlot

DEFAULT_AMBITS = [
    ("Àmbit artístic", "#EC4899"),
    ("Àmbit científic-tecnològic", "#10B981"),
    ("Àmbit lingüístic", "#6366F1"),
    ("Àmbit matemàtic", "#F59E0B"),
    ("Àmbit social", "#0EA5E9"),
]


def create_school(*, slug: str, name: str, with_defaults: bool = True) -> School:
    """Platform operation (owner role): create a school with roles and default settings."""
    from ipa.accounts.services import seed_system_roles

    school = School(slug=slug, name=name)
    school.full_clean()
    school.save()
    with school_context(school.id):
        seed_system_roles()
        if with_defaults:
            TimeSlot.objects.create(
                name="IPA", start_time=dt.time(11, 45), end_time=dt.time(13, 15)
            )
            for position, (ambit_name, color) in enumerate(DEFAULT_AMBITS):
                Ambit.objects.create(name=ambit_name, color=color, position=position)
        audit.record("school.created", target_type="school", target_id=school.id)
    return school


def update_school(school: School, changes: dict[str, Any], *, actor_id: Any) -> School:
    fields = [key for key, value in changes.items() if value is not None]
    for key in fields:
        setattr(school, key, changes[key])
    if fields:
        school.full_clean(exclude=["slug"])
        # Explicit column list: the runtime role may only UPDATE these columns.
        school.save(update_fields=[*fields, "updated_at"])
        audit.record(
            "school.settings_updated",
            actor_id=actor_id,
            target_type="school",
            target_id=school.id,
            metadata={"fields": sorted(fields)},
        )
    return school


def create_time_slot(data: dict[str, Any], *, actor_id: Any) -> TimeSlot:
    if TimeSlot.objects.filter(start_time=data["start_time"]).exists():
        raise Conflict("time_slot.duplicate_start")
    slot = TimeSlot.objects.create(**data)
    audit.record("time_slot.created", actor_id=actor_id, target_type="time_slot", target_id=slot.id)
    return slot


def delete_time_slot(slot: TimeSlot, *, actor_id: Any) -> None:
    try:
        with transaction.atomic():
            slot.delete()
    except ProtectedError:
        raise Conflict("time_slot.in_use", "Deactivate the time slot instead") from None
    audit.record("time_slot.deleted", actor_id=actor_id, target_type="time_slot", target_id=slot.id)


def delete_ambit(ambit: Ambit, *, actor_id: Any) -> None:
    try:
        with transaction.atomic():
            ambit.delete()
    except ProtectedError:
        raise Conflict("ambit.in_use", "Deactivate the àmbit instead") from None
    audit.record("ambit.deleted", actor_id=actor_id, target_type="ambit", target_id=ambit.id)
