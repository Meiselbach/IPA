from __future__ import annotations

import uuid

from django.db.models import Count, Q, QuerySet

from ipa.academics.models import AcademicYear, Group, GroupMembership
from ipa.accounts.models import User
from ipa.accounts.selectors import students
from ipa.core.permissions import Scope
from ipa.core.security import Principal


def current_academic_year() -> AcademicYear | None:
    return AcademicYear.objects.filter(is_current=True).first()


def tutored_groups(user_id: uuid.UUID) -> QuerySet[Group]:
    """Groups the user tutors in the current academic year."""
    return Group.objects.filter(tutor_id=user_id, academic_year__is_current=True)


def tutored_student_ids(user_id: uuid.UUID) -> QuerySet:
    return GroupMembership.objects.filter(
        group__in=tutored_groups(user_id), left_on__isnull=True
    ).values("student_id")


def visible_groups(caller: Principal) -> QuerySet[Group]:
    scopes = caller.scopes("groups.view")
    qs = Group.objects.select_related("academic_year", "tutor").annotate(
        student_count=Count("memberships", filter=Q(memberships__left_on__isnull=True))
    )
    if Scope.ALL in scopes:
        return qs
    if Scope.GROUP in scopes:
        return qs.filter(id__in=tutored_groups(caller.user_id).values("id"))
    return qs.none()


def visible_students(caller: Principal) -> QuerySet[User]:
    """Students the caller may look up, derived from their assignment-view scopes."""
    from ipa.assignments.selectors import taught_student_condition

    scopes = caller.scopes("assignments.view")
    base = students()
    if Scope.ALL in scopes:
        return base
    condition = Q(pk__in=[])
    if Scope.GROUP in scopes:
        condition |= Q(pk__in=tutored_student_ids(caller.user_id))
    if Scope.TAUGHT in scopes:
        condition |= taught_student_condition(caller.user_id)
    if Scope.OWN in scopes:
        condition |= Q(pk=caller.user_id)
    return base.filter(condition)
