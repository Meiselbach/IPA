from __future__ import annotations

import uuid
from collections.abc import Iterable

from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from ipa.accounts.models import User
from ipa.audit import services as audit
from ipa.core.errors import Conflict, NotFound
from ipa.spaces.models import Space, SpaceTeacher


def save_space(space: Space, *, actor: User) -> Space:
    created = space._state.adding
    try:
        with transaction.atomic():
            space.full_clean(exclude=["school"])
            space.save()
    except IntegrityError:
        raise Conflict("space.duplicate_name") from None
    audit.record(
        "space.created" if created else "space.updated",
        actor_id=actor.id,
        target_type="space",
        target_id=space.id,
    )
    return space


def delete_space(space: Space, *, actor: User) -> None:
    try:
        with transaction.atomic():
            SpaceTeacher.objects.filter(space=space).delete()
            space.delete()
    except ProtectedError:
        raise Conflict("space.in_use", "Mark the space as unavailable instead") from None
    audit.record("space.deleted", actor_id=actor.id, target_type="space", target_id=space.id)


def set_teacher_spaces(teacher: User, space_ids: Iterable[uuid.UUID], *, actor: User) -> None:
    ids = set(space_ids)
    if Space.objects.filter(pk__in=ids).count() != len(ids):
        raise NotFound("space.not_found")
    SpaceTeacher.objects.filter(teacher=teacher).exclude(space_id__in=ids).delete()
    existing = set(SpaceTeacher.objects.filter(teacher=teacher).values_list("space_id", flat=True))
    SpaceTeacher.objects.bulk_create(
        [SpaceTeacher(teacher=teacher, space_id=sid) for sid in ids - existing]
    )
    audit.record(
        "user.spaces_changed",
        actor_id=actor.id,
        target_type="user",
        target_id=teacher.id,
        metadata={"space_ids": sorted(str(i) for i in ids)},
    )
