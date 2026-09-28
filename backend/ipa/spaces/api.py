from __future__ import annotations

import uuid

from django.db.models import Prefetch, QuerySet
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Router, Schema, Status
from pydantic import Field

from ipa.core.permissions import Perm
from ipa.core.schemas import ERRORS, OkOut, PersonRef, Ref
from ipa.core.security import principal, requires
from ipa.schools.models import Ambit
from ipa.spaces import services
from ipa.spaces.models import Space, SpaceTeacher

router = Router()


class SpaceOut(Schema):
    id: uuid.UUID
    name: str
    ambit: Ref | None
    kind: str
    capacity: int
    location: str
    is_available: bool
    position: int
    assigned_to_me: bool
    # Only present for users who can manage spaces (teacher names are not shown to students).
    teachers: list[PersonRef] | None = None


class SpaceIn(Schema):
    name: str = Field(min_length=1, max_length=100)
    ambit_id: uuid.UUID | None = None
    kind: str = Field("", max_length=40)
    capacity: int = Field(ge=1, le=1000)
    location: str = Field("", max_length=100)
    is_available: bool = True
    position: int = Field(0, ge=0, le=1000)


class SpacePatch(Schema):
    name: str | None = Field(None, min_length=1, max_length=100)
    ambit_id: uuid.UUID | None = None
    clear_ambit: bool = False
    kind: str | None = Field(None, max_length=40)
    capacity: int | None = Field(None, ge=1, le=1000)
    location: str | None = Field(None, max_length=100)
    is_available: bool | None = None
    position: int | None = Field(None, ge=0, le=1000)


def _payload(space: Space, *, user_id: uuid.UUID, with_teachers: bool) -> dict[str, object]:
    teachers = [st.teacher for st in space.space_teachers.all()]
    return {
        "id": space.id,
        "name": space.name,
        "ambit": {"id": space.ambit.id, "name": space.ambit.name} if space.ambit else None,
        "kind": space.kind,
        "capacity": space.capacity,
        "location": space.location,
        "is_available": space.is_available,
        "position": space.position,
        "assigned_to_me": any(t.id == user_id for t in teachers),
        "teachers": (
            [{"id": t.id, "full_name": t.full_name} for t in teachers] if with_teachers else None
        ),
    }


def _queryset() -> QuerySet[Space]:
    return Space.objects.select_related("ambit").prefetch_related(
        Prefetch("space_teachers", queryset=SpaceTeacher.objects.select_related("teacher"))
    )


def _ambit(ambit_id: uuid.UUID | None) -> Ambit | None:
    return get_object_or_404(Ambit.objects, pk=ambit_id) if ambit_id else None


@router.get("", response={200: list[SpaceOut], **ERRORS})
@requires()
def list_spaces(request: HttpRequest) -> list[dict[str, object]]:
    caller = principal(request)
    managers = caller.has(Perm.SPACES_MANAGE) or caller.has(Perm.USERS_MANAGE)
    return [_payload(s, user_id=caller.user_id, with_teachers=managers) for s in _queryset()]


@router.post("", response={201: SpaceOut, **ERRORS})
@requires(Perm.SPACES_MANAGE)
def create_space(request: HttpRequest, payload: SpaceIn) -> Status:
    caller = principal(request)
    data = payload.dict()
    space = Space(
        **{k: v for k, v in data.items() if k != "ambit_id"}, ambit=_ambit(payload.ambit_id)
    )
    services.save_space(space, actor=caller.user)
    return Status(
        201, _payload(_queryset().get(pk=space.id), user_id=caller.user_id, with_teachers=True)
    )


@router.patch("/{uuid:space_id}", response={200: SpaceOut, **ERRORS})
@requires(Perm.SPACES_MANAGE)
def update_space(request: HttpRequest, space_id: uuid.UUID, payload: SpacePatch) -> dict:
    caller = principal(request)
    space = get_object_or_404(Space.objects, pk=space_id)
    data = payload.dict(exclude_unset=True)
    if payload.clear_ambit:
        space.ambit = None
    elif payload.ambit_id is not None:
        space.ambit = _ambit(payload.ambit_id)
    for key in ("name", "kind", "capacity", "location", "is_available", "position"):
        if data.get(key) is not None:
            setattr(space, key, data[key])
    services.save_space(space, actor=caller.user)
    return _payload(_queryset().get(pk=space.id), user_id=caller.user_id, with_teachers=True)


@router.delete("/{uuid:space_id}", response={200: OkOut, **ERRORS})
@requires(Perm.SPACES_MANAGE)
def delete_space(request: HttpRequest, space_id: uuid.UUID) -> OkOut:
    services.delete_space(
        get_object_or_404(Space.objects, pk=space_id), actor=principal(request).user
    )
    return OkOut()
