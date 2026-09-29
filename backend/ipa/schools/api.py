from __future__ import annotations

import uuid

from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Router, Status

from ipa.core.permissions import Perm
from ipa.core.schemas import ERRORS, OkOut
from ipa.core.security import principal, public, requires
from ipa.core.tenancy import require_school_id
from ipa.schools import services
from ipa.schools.models import Ambit, School, TimeSlot
from ipa.schools.schemas import (
    AmbitIn,
    AmbitOut,
    AmbitPatch,
    PublicSchoolOut,
    SchoolOut,
    SchoolPatch,
    TimeSlotIn,
    TimeSlotOut,
    TimeSlotPatch,
)

public_router = Router()
school_router = Router()


@public_router.get("/schools/{slug}", response={200: PublicSchoolOut, **ERRORS}, auth=None)
@public
def public_school(request: HttpRequest, slug: str) -> School:
    """Branding for the login page. Unknown or suspended schools are indistinguishable."""
    return get_object_or_404(School, slug=slug, status=School.Status.ACTIVE)


def _school() -> School:
    return School.objects.get(pk=require_school_id())


def _school_out(school: School) -> dict[str, object]:
    return {
        **{
            f: getattr(school, f)
            for f in (
                "id",
                "slug",
                "name",
                "timezone",
                "default_language",
                "teaching_weekdays",
                "enforce_capacity",
                "primary_color",
            )
        },
        "time_slots": list(TimeSlot.objects.all()),
        "ambits": list(Ambit.objects.all()),
    }


@school_router.get("", response={200: SchoolOut, **ERRORS})
@requires()
def get_school(request: HttpRequest) -> dict[str, object]:
    return _school_out(_school())


@school_router.patch("", response={200: SchoolOut, **ERRORS})
@requires(Perm.SCHOOL_MANAGE)
def patch_school(request: HttpRequest, payload: SchoolPatch) -> dict[str, object]:
    school = services.update_school(
        _school(), payload.dict(exclude_unset=True), actor_id=principal(request).user_id
    )
    return _school_out(school)


@school_router.get("/time-slots", response={200: list[TimeSlotOut], **ERRORS})
@requires()
def list_time_slots(request: HttpRequest) -> list[TimeSlot]:
    return list(TimeSlot.objects.all())


@school_router.post("/time-slots", response={201: TimeSlotOut, **ERRORS})
@requires(Perm.SCHOOL_MANAGE)
def create_time_slot(request: HttpRequest, payload: TimeSlotIn) -> Status:
    return Status(
        201, services.create_time_slot(payload.dict(), actor_id=principal(request).user_id)
    )


@school_router.patch("/time-slots/{uuid:slot_id}", response={200: TimeSlotOut, **ERRORS})
@requires(Perm.SCHOOL_MANAGE)
def patch_time_slot(request: HttpRequest, slot_id: uuid.UUID, payload: TimeSlotPatch) -> TimeSlot:
    slot = get_object_or_404(TimeSlot.objects, pk=slot_id)
    for key, value in payload.dict(exclude_unset=True).items():
        if value is not None:
            setattr(slot, key, value)
    slot.save()
    return slot


@school_router.delete("/time-slots/{uuid:slot_id}", response={200: OkOut, **ERRORS})
@requires(Perm.SCHOOL_MANAGE)
def delete_time_slot(request: HttpRequest, slot_id: uuid.UUID) -> OkOut:
    services.delete_time_slot(
        get_object_or_404(TimeSlot.objects, pk=slot_id), actor_id=principal(request).user_id
    )
    return OkOut()


@school_router.get("/ambits", response={200: list[AmbitOut], **ERRORS})
@requires()
def list_ambits(request: HttpRequest) -> list[Ambit]:
    return list(Ambit.objects.all())


@school_router.post("/ambits", response={201: AmbitOut, **ERRORS})
@requires(Perm.SCHOOL_MANAGE)
def create_ambit(request: HttpRequest, payload: AmbitIn) -> Status:
    from ipa.activities.services import ensure_a_la_carta_for_open_years
    from ipa.core.errors import Conflict

    if Ambit.objects.filter(name=payload.name).exists():
        raise Conflict("ambit.duplicate_name")
    ambit = Ambit.objects.create(**payload.dict())
    # Every àmbit gets its permanent "A la carta" proposal in the open academic years.
    ensure_a_la_carta_for_open_years(created_by=principal(request).user)
    return Status(201, ambit)


@school_router.patch("/ambits/{uuid:ambit_id}", response={200: AmbitOut, **ERRORS})
@requires(Perm.SCHOOL_MANAGE)
def patch_ambit(request: HttpRequest, ambit_id: uuid.UUID, payload: AmbitPatch) -> Ambit:
    from ipa.activities.services import ensure_a_la_carta_for_open_years, rename_a_la_carta

    ambit = get_object_or_404(Ambit.objects, pk=ambit_id)
    for key, value in payload.dict(exclude_unset=True).items():
        if value is not None:
            setattr(ambit, key, value)
    ambit.save()
    rename_a_la_carta(ambit)
    if ambit.is_active:
        ensure_a_la_carta_for_open_years(created_by=principal(request).user)
    return ambit


@school_router.delete("/ambits/{uuid:ambit_id}", response={200: OkOut, **ERRORS})
@requires(Perm.SCHOOL_MANAGE)
def delete_ambit(request: HttpRequest, ambit_id: uuid.UUID) -> OkOut:
    services.delete_ambit(
        get_object_or_404(Ambit.objects, pk=ambit_id), actor_id=principal(request).user_id
    )
    return OkOut()
