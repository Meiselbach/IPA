from __future__ import annotations

import datetime as dt
import uuid

from django.db.models import Count, Exists, OuterRef, Prefetch, Q, QuerySet, Sum

from ipa.academics.models import GroupMembership, Term
from ipa.academics.selectors import tutored_student_ids
from ipa.activities.selectors import taught_activity_ids
from ipa.assignments.models import Assignment
from ipa.core.permissions import Scope
from ipa.core.security import Principal


def taught_booking_condition(user_id: uuid.UUID, prefix: str = "") -> Q:
    """Bookings in the teacher's weekly slots, or on dates they substitute."""
    from ipa.scheduling.models import SlotOverride

    substituted = SlotOverride.objects.filter(
        substitute_id=user_id,
        slot_id=OuterRef(f"{prefix}slot_id"),
        date=OuterRef(f"{prefix}date"),
    )
    return Q(**{f"{prefix}slot__teacher_id": user_id}) | Q(Exists(substituted))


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
        from ipa.scheduling.models import Booking

        in_my_slots = Booking.objects.filter(
            taught_booking_condition(caller.user_id), assignment_id=OuterRef("pk")
        )
        condition |= Q(activity_id__in=taught_activity_ids(caller.user_id)) | Q(Exists(in_my_slots))
    return condition


def taught_student_condition(user_id: uuid.UUID) -> Q:
    """Users who booked the teacher's slots or hold one of the teacher's proposals."""
    from ipa.scheduling.models import Booking

    booked = Booking.objects.filter(taught_booking_condition(user_id)).values("student_id")
    assigned = Assignment.objects.filter(activity_id__in=taught_activity_ids(user_id)).values(
        "student_id"
    )
    return Q(pk__in=booked) | Q(pk__in=assigned)


def scoped(caller: Principal, family: str) -> QuerySet[Assignment]:
    condition = scope_condition(caller, family)
    qs = Assignment.objects.all()
    return qs if condition is None else qs.filter(condition)


def in_scope(caller: Principal, family: str, assignment: Assignment) -> bool:
    return scoped(caller, family).filter(pk=assignment.pk).exists()


def with_details(qs: QuerySet[Assignment]) -> QuerySet[Assignment]:
    attended = Q(bookings__attended_at__isnull=False)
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
                "student__group_memberships",
                queryset=GroupMembership.objects.select_related("group").filter(
                    group__academic_year__is_current=True, left_on__isnull=True
                ),
                to_attr="current_memberships",
            ),
        )
        .annotate(
            class_count=Count("bookings", filter=attended, distinct=True),
            minutes=Sum("bookings__minutes", filter=attended),
            planned_count=Count(
                "bookings",
                filter=Q(bookings__cancelled_at__isnull=True, bookings__attended_at__isnull=True),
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
    """Any lifecycle date or attended session falls within the term."""
    from ipa.scheduling.models import Booking

    attended = Booking.objects.filter(
        assignment_id=OuterRef("pk"), attended_at__isnull=False, date__range=(start, end)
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


def activity_ref(activity: object) -> dict[str, object]:
    a = activity
    return {
        "id": a.id,  # type: ignore[attr-defined]
        "title": a.title,  # type: ignore[attr-defined]
        "status": a.status,  # type: ignore[attr-defined]
        "is_a_la_carta": a.is_a_la_carta,  # type: ignore[attr-defined]
        "ambit": {
            "id": a.ambit.id,  # type: ignore[attr-defined]
            "name": a.ambit.name,  # type: ignore[attr-defined]
            "color": a.ambit.color,  # type: ignore[attr-defined]
        },
        "space": {"id": a.space.id, "name": a.space.name} if a.space else None,  # type: ignore[attr-defined]
        "academic_year": {"id": a.academic_year.id, "name": a.academic_year.name},  # type: ignore[attr-defined]
    }


def assignment_payload(assignment: Assignment, *, include_notes: bool) -> dict[str, object]:
    memberships = getattr(assignment.student, "current_memberships", [])
    return {
        "id": assignment.id,
        "status": assignment.status,
        "student": {
            "id": assignment.student.id,
            "full_name": assignment.student.full_name,
            "groups": [m.group.name for m in memberships],
        },
        "activity": activity_ref(assignment.activity),
        "assigned_by": {
            "id": assignment.assigned_by.id,
            "full_name": assignment.assigned_by.full_name,
        },
        "assigned_at": assignment.assigned_at,
        "started_at": assignment.started_at,
        "closed_at": assignment.closed_at,
        "notes": assignment.notes if include_notes else None,
        "class_count": getattr(assignment, "class_count", 0),
        "minutes": getattr(assignment, "minutes", None) or 0,
        "planned_count": getattr(assignment, "planned_count", 0),
    }
