from __future__ import annotations

import datetime as dt
import uuid

from django.db.models import Count, Exists, F, OuterRef, Prefetch, Q, QuerySet

from ipa.academics.models import GroupMembership, Term
from ipa.academics.selectors import tutored_student_ids
from ipa.activities.selectors import taught_activity_ids, teacher_space_ids
from ipa.assignments.models import Assignment, Attendance, Enrollment
from ipa.core.permissions import Scope
from ipa.core.security import Principal


def scope_condition(caller: Principal, family: str) -> Q | None:
    """Q-object restricting assignments to the caller's scopes for a permission family.

    ``None`` means "everything in the school" (scope ``all``).
    """
    scopes = caller.scopes(family)
    if Scope.ALL in scopes:
        return None
    condition = Q(pk__in=[])
    if Scope.OWN in scopes:
        condition |= Q(student_id=caller.user_id)
    if Scope.GROUP in scopes:
        condition |= Q(student_id__in=tutored_student_ids(caller.user_id))
    if Scope.TAUGHT in scopes:
        condition |= Q(activity_id__in=taught_activity_ids(caller.user_id))
    return condition


def scoped(caller: Principal, family: str) -> QuerySet[Assignment]:
    condition = scope_condition(caller, family)
    qs = Assignment.objects.all()
    return qs if condition is None else qs.filter(condition)


def in_scope(caller: Principal, family: str, assignment: Assignment) -> bool:
    return scoped(caller, family).filter(pk=assignment.pk).exists()


def with_details(qs: QuerySet[Assignment]) -> QuerySet[Assignment]:
    return (
        qs.select_related(
            "student",
            "activity__ambit",
            "activity__space",
            "activity__academic_year",
            "assigned_by",
        )
        .prefetch_related(
            Prefetch(
                "enrollments",
                queryset=Enrollment.objects.filter(removed_at__isnull=True)
                .select_related("time_slot", "session__space")
                .order_by("weekday", "time_slot__start_time"),
                to_attr="active_enrollments",
            ),
            Prefetch(
                "student__group_memberships",
                queryset=GroupMembership.objects.select_related("group").filter(
                    group__academic_year__is_current=True
                ),
                to_attr="current_memberships",
            ),
        )
        .annotate(
            class_count=Count(
                "enrollments__attendance",
                filter=Q(enrollments__attendance__kind=Attendance.Kind.CLASS),
                distinct=True,
            ),
            # Placements that were active while the assignment was open (closing ends them).
            planned_count=Count(
                "enrollments",
                filter=Q(enrollments__removed_at__isnull=True)
                | Q(enrollments__removed_at__gte=F("closed_at")),
                distinct=True,
            ),
        )
    )


def filter_assignments(
    qs: QuerySet[Assignment],
    *,
    student_id: uuid.UUID | None = None,
    statuses: list[str] | None = None,
    activity_id: uuid.UUID | None = None,
    group_id: uuid.UUID | None = None,
    academic_year_id: uuid.UUID | None = None,
    term_id: uuid.UUID | None = None,
    search: str | None = None,
) -> QuerySet[Assignment]:
    if student_id:
        qs = qs.filter(student_id=student_id)
    if statuses:
        qs = qs.filter(status__in=statuses)
    if activity_id:
        qs = qs.filter(activity_id=activity_id)
    if group_id:
        qs = qs.filter(student__group_memberships__group_id=group_id)
    if academic_year_id:
        qs = qs.filter(activity__academic_year_id=academic_year_id)
    if term_id:
        term = Term.objects.filter(pk=term_id).first()
        if term is None:
            return qs.none()
        qs = qs.filter(_dates_within(term.start_date, term.end_date))
    if search:
        qs = qs.filter(
            Q(student__full_name__icontains=search) | Q(activity__title__icontains=search)
        )
    return qs.distinct()


def _dates_within(start: dt.date, end: dt.date) -> Q:
    """Reference semantics: any lifecycle date or attendance date falls within the term."""
    attended = Attendance.objects.filter(
        enrollment__assignment_id=OuterRef("pk"), date__range=(start, end)
    )
    return (
        Q(assigned_at__date__range=(start, end))
        | Q(started_at__date__range=(start, end))
        | Q(closed_at__date__range=(start, end))
        | Q(Exists(attended))
    )


def can_see_notes(caller: Principal) -> bool:
    """Notes are staff observations: never shown to students."""
    return bool(caller.scopes("assignments.view") - {Scope.OWN})


def assignment_payload(assignment: Assignment, *, include_notes: bool) -> dict[str, object]:
    activity = assignment.activity
    placements = [
        {
            "enrollment_id": e.id,
            "session_id": e.session_id,
            "weekday": e.weekday,
            "time_slot": {
                "id": e.time_slot.id,
                "name": e.time_slot.name,
                "start_time": e.time_slot.start_time,
                "end_time": e.time_slot.end_time,
            },
            "space": (
                {"id": e.session.space.id, "name": e.session.space.name}
                if e.session.space
                else None
            ),
        }
        for e in getattr(assignment, "active_enrollments", [])
    ]
    memberships = getattr(assignment.student, "current_memberships", [])
    return {
        "id": assignment.id,
        "status": assignment.status,
        "student": {
            "id": assignment.student.id,
            "full_name": assignment.student.full_name,
            "groups": [m.group.name for m in memberships],
        },
        "activity": {
            "id": activity.id,
            "title": activity.title,
            "status": activity.status,
            "ambit": {
                "id": activity.ambit.id,
                "name": activity.ambit.name,
                "color": activity.ambit.color,
            },
            "space": {"id": activity.space.id, "name": activity.space.name}
            if activity.space
            else None,
            "academic_year": {"id": activity.academic_year.id, "name": activity.academic_year.name},
        },
        "assigned_by": {
            "id": assignment.assigned_by.id,
            "full_name": assignment.assigned_by.full_name,
        },
        "assigned_at": assignment.assigned_at,
        "started_at": assignment.started_at,
        "closed_at": assignment.closed_at,
        "notes": assignment.notes if include_notes else None,
        "class_count": getattr(assignment, "class_count", 0),
        "planned_count": getattr(assignment, "planned_count", len(placements)),
        "placements": placements,
    }


# ---------------------------------------------------------------- timetable scopes


def sessions_in_schedule_scope(caller: Principal) -> Q | None:
    """Sessions whose rosters the caller may open (``None`` = all sessions)."""
    scopes = caller.scopes("schedule.view")
    if Scope.ALL in scopes:
        return None
    condition = Q(pk__in=[])
    taught = sessions_in_schedule_scope_taught(caller)
    if taught is not None:
        condition |= taught
    if Scope.GROUP in scopes:
        condition |= Q(
            enrollments__student_id__in=tutored_student_ids(caller.user_id),
            enrollments__removed_at__isnull=True,
        )
    return condition


def sessions_in_schedule_scope_taught(caller: Principal) -> Q | None:
    """Sessions a teacher is connected to (their activities, their spaces, or instructed)."""
    if Scope.TAUGHT not in caller.scopes("schedule.view"):
        return None
    uid = caller.user_id
    return (
        Q(activity_id__in=taught_activity_ids(uid))
        | Q(space_id__in=teacher_space_ids(uid))
        | Q(instructor_id=uid)
    )


def roster_student_filter(caller: Principal, session_is_taught: bool) -> Q | None:
    """Within a visible session: which enrollments the caller may see."""
    scopes = caller.scopes("schedule.view")
    if Scope.ALL in scopes or (Scope.TAUGHT in scopes and session_is_taught):
        return None
    if Scope.GROUP in scopes:
        return Q(student_id__in=tutored_student_ids(caller.user_id))
    return Q(pk__in=[])
