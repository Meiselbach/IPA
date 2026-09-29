from __future__ import annotations

import uuid
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone

from ipa.academics.models import AcademicYear
from ipa.accounts.models import User
from ipa.activities.models import Activity
from ipa.audit import services as audit
from ipa.core.errors import BusinessRuleViolation, Conflict, NotFound
from ipa.schools.models import Ambit
from ipa.spaces.models import Space

A_LA_CARTA_TITLE = "A la carta — {ambit}"


def _resolve(model: Any, pk: uuid.UUID | None, code: str) -> Any:
    if pk is None:
        return None
    obj = model.objects.filter(pk=pk).first()
    if obj is None:
        raise NotFound(code)
    return obj


def create_activity(
    *,
    actor: User,
    title: str,
    description: str,
    ambit_id: uuid.UUID,
    academic_year_id: uuid.UUID,
    space_id: uuid.UUID | None,
) -> Activity:
    activity = Activity.objects.create(
        title=title.strip(),
        description=description.strip(),
        ambit=_resolve(Ambit, ambit_id, "ambit.not_found"),
        academic_year=_resolve(AcademicYear, academic_year_id, "academic_year.not_found"),
        space=_resolve(Space, space_id, "space.not_found"),
        created_by=actor,
    )
    audit.record(
        "activity.created", actor_id=actor.id, target_type="activity", target_id=activity.id
    )
    return activity


def update_activity(activity: Activity, changes: dict[str, Any], *, actor: User) -> Activity:
    if activity.status == Activity.Status.COMPLETED:
        raise BusinessRuleViolation("activity.completed", "Finished proposals cannot be edited")
    if changes.get("title") is not None and not activity.is_a_la_carta:
        activity.title = changes["title"].strip()
    if changes.get("description") is not None:
        activity.description = changes["description"].strip()
    if changes.get("ambit_id") is not None and not activity.is_a_la_carta:
        activity.ambit = _resolve(Ambit, changes["ambit_id"], "ambit.not_found")
    new_year = changes.get("academic_year_id")
    if new_year is not None and new_year != activity.academic_year_id:
        if activity.assignments.exists() or activity.is_a_la_carta:
            raise BusinessRuleViolation("activity.year_locked")
        activity.academic_year = _resolve(AcademicYear, new_year, "academic_year.not_found")
    if "space_id" in changes and not activity.is_a_la_carta:
        space_id = changes["space_id"]
        if space_id is None and activity.status != Activity.Status.DRAFT:
            raise BusinessRuleViolation("activity.space_required", "Assign a room first")
        activity.space = _resolve(Space, space_id, "space.not_found")
    activity.save()
    audit.record(
        "activity.updated",
        actor_id=actor.id,
        target_type="activity",
        target_id=activity.id,
        metadata={"fields": sorted(changes)},
    )
    return activity


TRANSITIONS: dict[str, tuple[str, str]] = {
    # target: (required current status, timestamp field)
    Activity.Status.PROPOSED: (Activity.Status.DRAFT, "proposed_at"),
    Activity.Status.IN_PROGRESS: (Activity.Status.PROPOSED, "started_at"),
    Activity.Status.COMPLETED: (Activity.Status.IN_PROGRESS, "completed_at"),
}


@transaction.atomic
def change_status(activity: Activity, target: str, *, actor: User) -> Activity:
    """DRAFT → PROPOSED → IN_PROGRESS → COMPLETED (permissions are checked by the caller)."""
    activity = Activity.objects.select_for_update().get(pk=activity.pk)
    if activity.is_a_la_carta:
        raise BusinessRuleViolation("activity.a_la_carta_fixed")
    if target not in TRANSITIONS:
        raise BusinessRuleViolation("activity.invalid_status")
    required, field = TRANSITIONS[target]
    if activity.status != required:
        raise BusinessRuleViolation(
            "activity.invalid_transition", params={"from": activity.status, "to": target}
        )
    if target == Activity.Status.PROPOSED and activity.space_id is None:
        raise BusinessRuleViolation("activity.space_required", "Assign a room first")
    activity.status = target
    setattr(activity, field, timezone.now())
    activity.save()
    audit.record(
        "activity.status_changed",
        actor_id=actor.id,
        target_type="activity",
        target_id=activity.id,
        metadata={"status": target},
    )
    return activity


def delete_activity(activity: Activity, *, actor: User) -> None:
    if activity.is_a_la_carta:
        raise BusinessRuleViolation("activity.a_la_carta_fixed")
    if activity.assignments.exists():
        raise Conflict("activity.has_assignments", "Finish the proposal instead")
    try:
        with transaction.atomic():
            activity.delete()
    except IntegrityError:
        raise Conflict("activity.in_use") from None
    audit.record(
        "activity.deleted", actor_id=actor.id, target_type="activity", target_id=activity.id
    )


# ------------------------------------------------------------------ "A la carta" proposals


def ensure_a_la_carta(
    academic_year: AcademicYear, *, created_by: User | None = None
) -> list[Activity]:
    """Create the missing permanent "A la carta — {àmbit}" proposals of a year.

    ``created_by`` defaults to the school's first administrator; without any user the call
    is a no-op (the proposals are created once the school has its first account).
    """
    owner = created_by or _default_owner()
    if owner is None:
        return []
    existing = set(
        Activity.objects.filter(academic_year=academic_year, is_a_la_carta=True).values_list(
            "ambit_id", flat=True
        )
    )
    now = timezone.now()
    created = []
    for ambit in Ambit.objects.filter(is_active=True).exclude(pk__in=existing):
        created.append(
            Activity.objects.create(
                title=A_LA_CARTA_TITLE.format(ambit=ambit.name),
                description="",
                ambit=ambit,
                academic_year=academic_year,
                is_a_la_carta=True,
                status=Activity.Status.IN_PROGRESS,
                created_by=owner,
                proposed_at=now,
                started_at=now,
            )
        )
    return created


def ensure_a_la_carta_for_open_years(*, created_by: User | None = None) -> None:
    today = timezone.localdate()
    for year in AcademicYear.objects.filter(end_date__gte=today):
        ensure_a_la_carta(year, created_by=created_by)


def rename_a_la_carta(ambit: Ambit) -> None:
    Activity.objects.filter(ambit=ambit, is_a_la_carta=True).update(
        title=A_LA_CARTA_TITLE.format(ambit=ambit.name)
    )


def _default_owner() -> User | None:
    from ipa.core.permissions import RoleTemplate

    return (
        User.objects.filter(
            user_roles__role__code=RoleTemplate.SCHOOL_ADMIN, status=User.Status.ACTIVE
        )
        .order_by("created_at")
        .first()
        or User.objects.order_by("created_at").first()
    )
