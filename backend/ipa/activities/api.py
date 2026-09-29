from __future__ import annotations

import uuid

from django.db.models import Count, Q, QuerySet
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Router, Status

from ipa.activities import selectors, services
from ipa.activities.models import Activity, ActivitySession
from ipa.activities.schemas import ActivityIn, ActivityOut, ActivityPatch, SessionOut, SessionPatch
from ipa.core.errors import NotFound
from ipa.core.ordering import by_text
from ipa.core.permissions import Perm
from ipa.core.schemas import ERRORS, OkOut
from ipa.core.security import Principal, principal, requires
from ipa.core.tenancy import require_school_id
from ipa.schools.models import School

router = Router()
sessions_router = Router()

MANAGE = (Perm.ACTIVITIES_MANAGE_OWN, Perm.ACTIVITIES_MANAGE_ALL)


def activity_payload(activity: Activity, caller: Principal) -> dict[str, object]:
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
        "status": activity.status,
        "created_by": {"id": activity.created_by.id, "full_name": activity.created_by.full_name},
        "published_at": activity.published_at,
        "archived_at": activity.archived_at,
        "assignment_count": getattr(activity, "assignment_count", 0),
        "session_count": getattr(activity, "session_count", 0),
        "can_manage": selectors.can_manage(caller, activity),
    }


def session_payload(session: ActivitySession) -> dict[str, object]:
    slot = session.time_slot
    return {
        "id": session.id,
        "activity_id": session.activity_id,
        "weekday": session.weekday,
        "time_slot": {
            "id": slot.id,
            "name": slot.name,
            "start_time": slot.start_time,
            "end_time": slot.end_time,
        },
        "space": {"id": session.space.id, "name": session.space.name} if session.space else None,
        "instructor": (
            {"id": session.instructor.id, "full_name": session.instructor.full_name}
            if session.instructor
            else None
        ),
        "status": session.status,
        "enrolled_count": getattr(session, "enrolled_count", 0),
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


def _school() -> School:
    return School.objects.get(pk=require_school_id())


@router.get("", response={200: list[ActivityOut], **ERRORS})
@requires(Perm.ACTIVITIES_VIEW, *MANAGE)
def list_activities(
    request: HttpRequest,
    status: str | None = None,
    academic_year_id: uuid.UUID | None = None,
    ambit_id: uuid.UUID | None = None,
    space_id: uuid.UUID | None = None,
    mine: bool = False,
    search: str | None = None,
) -> list[dict[str, object]]:
    caller = principal(request)
    qs = selectors.visible_activities(caller)
    if status:
        qs = qs.filter(status=status)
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
    qs = selectors.with_details(qs).order_by(by_text("title"), "id")[:500]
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


@router.post("/{uuid:activity_id}/publish", response={200: ActivityOut, **ERRORS})
@requires(*MANAGE)
def publish_activity(request: HttpRequest, activity_id: uuid.UUID) -> dict[str, object]:
    caller = principal(request)
    services.publish_activity(_managed(caller, activity_id), actor=caller.user, school=_school())
    return activity_payload(_visible(caller, activity_id), caller)


@router.post("/{uuid:activity_id}/archive", response={200: ActivityOut, **ERRORS})
@requires(*MANAGE)
def archive_activity(request: HttpRequest, activity_id: uuid.UUID) -> dict[str, object]:
    caller = principal(request)
    services.archive_activity(_managed(caller, activity_id), actor=caller.user)
    return activity_payload(_visible(caller, activity_id), caller)


@router.delete("/{uuid:activity_id}", response={200: OkOut, **ERRORS})
@requires(*MANAGE)
def delete_activity(request: HttpRequest, activity_id: uuid.UUID) -> OkOut:
    caller = principal(request)
    services.delete_activity(_managed(caller, activity_id), actor=caller.user)
    return OkOut()


def _sessions_qs() -> QuerySet[ActivitySession]:
    return ActivitySession.objects.select_related("time_slot", "space", "instructor").annotate(
        enrolled_count=Count("enrollments", filter=Q(enrollments__removed_at__isnull=True))
    )


@router.get("/{uuid:activity_id}/sessions", response={200: list[SessionOut], **ERRORS})
@requires(Perm.ACTIVITIES_VIEW, *MANAGE)
def list_sessions(request: HttpRequest, activity_id: uuid.UUID) -> list[dict[str, object]]:
    activity = _visible(principal(request), activity_id)
    return [session_payload(s) for s in _sessions_qs().filter(activity=activity)]


def _managed_session(caller: Principal, session_id: uuid.UUID) -> ActivitySession:
    session = get_object_or_404(_sessions_qs(), pk=session_id)
    _managed(caller, session.activity_id)
    return session


@sessions_router.patch("/{uuid:session_id}", response={200: SessionOut, **ERRORS})
@requires(*MANAGE)
def update_session(
    request: HttpRequest, session_id: uuid.UUID, payload: SessionPatch
) -> dict[str, object]:
    caller = principal(request)
    session = _managed_session(caller, session_id)
    services.update_session(session, payload.dict(exclude_unset=True), actor=caller.user)
    return session_payload(_sessions_qs().get(pk=session_id))


@sessions_router.delete("/{uuid:session_id}", response={200: OkOut, **ERRORS})
@requires(*MANAGE)
def delete_session(request: HttpRequest, session_id: uuid.UUID) -> OkOut:
    caller = principal(request)
    services.delete_session(_managed_session(caller, session_id), actor=caller.user)
    return OkOut()
