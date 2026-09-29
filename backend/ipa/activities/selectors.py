from __future__ import annotations

import uuid

from django.db.models import Count, Q, QuerySet

from ipa.activities.models import Activity
from ipa.core.permissions import Perm
from ipa.core.security import Principal
from ipa.spaces.models import SpaceTeacher


def teacher_space_ids(user_id: uuid.UUID) -> QuerySet:
    """Rooms assigned to a teacher by the administration."""
    return SpaceTeacher.objects.filter(teacher_id=user_id).values("space_id")


def slot_space_ids(user_id: uuid.UUID) -> QuerySet:
    """Rooms where the teacher has a weekly slot or a substitution."""
    from ipa.scheduling.models import SlotOverride, WeeklySlot

    return WeeklySlot.objects.filter(
        Q(teacher_id=user_id)
        | Q(pk__in=SlotOverride.objects.filter(substitute_id=user_id).values("slot_id"))
    ).values("space_id")


def taught_activity_ids(user_id: uuid.UUID) -> QuerySet:
    """Activities connected to a teacher: created by them, or offered in their rooms."""
    return (
        Activity.objects.filter(
            Q(created_by_id=user_id)
            | Q(space_id__in=teacher_space_ids(user_id))
            | Q(space_id__in=slot_space_ids(user_id))
        )
        .values("id")
        .distinct()
    )


def with_details(qs: QuerySet[Activity]) -> QuerySet[Activity]:
    return qs.select_related("ambit", "academic_year", "space", "created_by").annotate(
        assignment_count=Count("assignments", distinct=True),
    )


def visible_activities(caller: Principal) -> QuerySet[Activity]:
    if caller.has(Perm.ACTIVITIES_MANAGE_ALL):
        return Activity.objects.all()
    condition = Q(pk__in=[])
    if caller.has(Perm.ACTIVITIES_VIEW):
        condition |= ~Q(status=Activity.Status.DRAFT)
    if caller.has(Perm.ACTIVITIES_MANAGE_OWN):
        condition |= Q(created_by_id=caller.user_id)
    return Activity.objects.filter(condition)


def can_manage(caller: Principal, activity: Activity) -> bool:
    if activity.is_a_la_carta:
        # Permanent proposals follow their àmbit; only the administration edits them.
        return caller.has(Perm.ACTIVITIES_MANAGE_ALL)
    if caller.has(Perm.ACTIVITIES_MANAGE_ALL):
        return True
    return caller.has(Perm.ACTIVITIES_MANAGE_OWN) and activity.created_by_id == caller.user_id


def usable_in_space_condition(space_id: uuid.UUID, ambit_id: uuid.UUID | None) -> Q:
    """Proposals a teacher may choose in a room: its own activities, or the A la carta
    proposal of the room's àmbit (usable in any room of that àmbit)."""
    condition = Q(space_id=space_id, is_a_la_carta=False)
    if ambit_id is not None:
        condition |= Q(is_a_la_carta=True, ambit_id=ambit_id)
    return condition
