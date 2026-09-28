from __future__ import annotations

import uuid

from django.db.models import Count, Q, QuerySet

from ipa.activities.models import Activity
from ipa.core.permissions import Perm
from ipa.core.security import Principal
from ipa.spaces.models import SpaceTeacher


def teacher_space_ids(user_id: uuid.UUID) -> QuerySet:
    return SpaceTeacher.objects.filter(teacher_id=user_id).values("space_id")


def taught_activity_ids(user_id: uuid.UUID) -> QuerySet:
    """Activities connected to a teacher: created by them, in their spaces, or instructed."""
    spaces = teacher_space_ids(user_id)
    return (
        Activity.objects.filter(
            Q(created_by_id=user_id)
            | Q(space_id__in=spaces)
            | Q(sessions__space_id__in=spaces)
            | Q(sessions__instructor_id=user_id)
        )
        .values("id")
        .distinct()
    )


def taught_student_ids(user_id: uuid.UUID) -> QuerySet:
    from ipa.assignments.models import Assignment

    return Assignment.objects.filter(activity_id__in=taught_activity_ids(user_id)).values(
        "student_id"
    )


def with_details(qs: QuerySet[Activity]) -> QuerySet[Activity]:
    return qs.select_related("ambit", "academic_year", "space", "created_by").annotate(
        assignment_count=Count("assignments", distinct=True),
        session_count=Count("sessions", distinct=True),
    )


def visible_activities(caller: Principal) -> QuerySet[Activity]:
    if caller.has(Perm.ACTIVITIES_MANAGE_ALL):
        return Activity.objects.all()
    condition = Q(pk__in=[])
    if caller.has(Perm.ACTIVITIES_VIEW):
        condition |= Q(status=Activity.Status.PUBLISHED)
    if caller.has(Perm.ACTIVITIES_MANAGE_OWN):
        condition |= Q(created_by_id=caller.user_id)
    return Activity.objects.filter(condition)


def can_manage(caller: Principal, activity: Activity) -> bool:
    if caller.has(Perm.ACTIVITIES_MANAGE_ALL):
        return True
    return caller.has(Perm.ACTIVITIES_MANAGE_OWN) and activity.created_by_id == caller.user_id
