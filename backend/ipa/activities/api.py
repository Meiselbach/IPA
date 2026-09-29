from __future__ import annotations

import uuid

from django.db.models import Q
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Router, Status

from ipa.activities import selectors, services
from ipa.activities.models import Activity
from ipa.activities.schemas import ActivityIn, ActivityOut, ActivityPatch, ActivityStatusIn
from ipa.core.errors import Forbidden, NotFound
from ipa.core.ordering import by_text
from ipa.core.permissions import Perm
from ipa.core.schemas import ERRORS, OkOut
from ipa.core.security import Principal, principal, requires

router = Router()

MANAGE = (Perm.ACTIVITIES_MANAGE_OWN, Perm.ACTIVITIES_MANAGE_ALL)


def activity_payload(activity: Activity, caller: Principal) -> dict[str, object]:
    manage = selectors.can_manage(caller, activity)
    return {
        "id": activity.id,
        "title": activity.title,
        "description": activity.description,
        "ambit": {
            "id": activity.ambit.id,
            "name": activity.ambit.name,
            "color": activity.ambit.color,
        },
        "academic_year": {"id": activity.academic_year.id, "name": activity.academic_year.name},
        "space": {"id": activity.space.id, "name": activity.space.name} if activity.space else None,
        "is_a_la_carta": activity.is_a_la_carta,
        "status": activity.status,
        "created_by": {"id": activity.created_by.id, "full_name": activity.created_by.full_name},
        "proposed_at": activity.proposed_at,
        "started_at": activity.started_at,
        "completed_at": activity.completed_at,
        "assignment_count": getattr(activity, "assignment_count", 0),
        "can_manage": manage,
        "can_start": manage
        and caller.has(Perm.ACTIVITIES_START)
        and activity.status == Activity.Status.PROPOSED,
    }


def _visible(caller: Principal, activity_id: uuid.UUID) -> Activity:
    return get_object_or_404(
        selectors.with_details(selectors.visible_activities(caller)), pk=activity_id
    )


def _managed(caller: Principal, activity_id: uuid.UUID) -> Activity:
    activity = _visible(caller, activity_id)
    if not selectors.can_manage(caller, activity):
        raise NotFound()
    return activity


@router.get("", response={200: list[ActivityOut], **ERRORS})
@requires(Perm.ACTIVITIES_VIEW, *MANAGE)
def list_activities(
    request: HttpRequest,
    status: str | None = None,
    academic_year_id: uuid.UUID | None = None,
    ambit_id: uuid.UUID | None = None,
    space_id: uuid.UUID | None = None,
    mine: bool = False,
    assignable: bool = False,
    search: str | None = None,
) -> list[dict[str, object]]:
    caller = principal(request)
    qs = selectors.visible_activities(caller)
    if status:
        qs = qs.filter(status__in=status.split(","))
    if assignable:
        qs = qs.filter(status__in=Activity.ASSIGNABLE_STATUSES)
    if academic_year_id:
        qs = qs.filter(academic_year_id=academic_year_id)
    if ambit_id:
        qs = qs.filter(ambit_id=ambit_id)
    if space_id:
        qs = qs.filter(space_id=space_id)
    if mine:
        qs = qs.filter(created_by_id=caller.user_id)
    if search:
        qs = qs.filter(Q(title__icontains=search) | Q(description__icontains=search))
    qs = selectors.with_details(qs).order_by("is_a_la_carta", by_text("title"), "id")[:500]
    return [activity_payload(a, caller) for a in qs]


@router.get("/{uuid:activity_id}", response={200: ActivityOut, **ERRORS})
@requires(Perm.ACTIVITIES_VIEW, *MANAGE)
def get_activity(request: HttpRequest, activity_id: uuid.UUID) -> dict[str, object]:
    caller = principal(request)
    return activity_payload(_visible(caller, activity_id), caller)


@router.post("", response={201: ActivityOut, **ERRORS})
@requires(*MANAGE)
def create_activity(request: HttpRequest, payload: ActivityIn) -> Status:
    caller = principal(request)
    activity = services.create_activity(actor=caller.user, **payload.dict())
    return Status(201, activity_payload(_visible(caller, activity.id), caller))


@router.patch("/{uuid:activity_id}", response={200: ActivityOut, **ERRORS})
@requires(*MANAGE)
def update_activity(
    request: HttpRequest, activity_id: uuid.UUID, payload: ActivityPatch
) -> dict[str, object]:
    caller = principal(request)
    activity = _managed(caller, activity_id)
    services.update_activity(activity, payload.dict(exclude_unset=True), actor=caller.user)
    return activity_payload(_visible(caller, activity_id), caller)


@router.post("/{uuid:activity_id}/status", response={200: ActivityOut, **ERRORS})
@requires(*MANAGE)
def change_status(
    request: HttpRequest, activity_id: uuid.UUID, payload: ActivityStatusIn
) -> dict[str, object]:
    caller = principal(request)
    activity = _managed(caller, activity_id)
    if payload.status == Activity.Status.IN_PROGRESS and not caller.has(Perm.ACTIVITIES_START):
        # School requirement: only a teacher moves a proposal to "En curs".
        raise Forbidden("activity.start_teacher_only", "Only a teacher can start a proposal")
    services.change_status(activity, payload.status, actor=caller.user)
    return activity_payload(_visible(caller, activity_id), caller)


@router.delete("/{uuid:activity_id}", response={200: OkOut, **ERRORS})
@requires(*MANAGE)
def delete_activity(request: HttpRequest, activity_id: uuid.UUID) -> OkOut:
    caller = principal(request)
    services.delete_activity(_managed(caller, activity_id), actor=caller.user)
    return OkOut()
