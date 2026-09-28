from __future__ import annotations

import uuid
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone

from ipa.academics.models import AcademicYear
from ipa.accounts.models import User
from ipa.activities.models import Activity, ActivitySession
from ipa.audit import services as audit
from ipa.core.errors import BusinessRuleViolation, Conflict, NotFound
from ipa.schools.models import Ambit, School, TimeSlot
from ipa.spaces.models import Space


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
    if activity.status == Activity.Status.ARCHIVED:
        raise BusinessRuleViolation("activity.archived", "Archived activities cannot be edited")
    old_space_id = activity.space_id
    if changes.get("title") is not None:
        activity.title = changes["title"].strip()
    if changes.get("description") is not None:
        activity.description = changes["description"].strip()
    if changes.get("ambit_id") is not None:
        activity.ambit = _resolve(Ambit, changes["ambit_id"], "ambit.not_found")
    new_year = changes.get("academic_year_id")
    if new_year is not None and new_year != activity.academic_year_id:
        if activity.assignments.exists():
            raise BusinessRuleViolation("activity.year_locked")
        activity.academic_year = _resolve(AcademicYear, new_year, "academic_year.not_found")
    if changes.get("space_id") is not None:
        activity.space = _resolve(Space, changes["space_id"], "space.not_found")
    activity.save()
    if activity.space_id != old_space_id and activity.space_id is not None:
        # Sessions that used the previous default space follow the activity.
        previous = (
            activity.sessions.filter(space__isnull=True)
            if old_space_id is None
            else activity.sessions.filter(space_id=old_space_id)
        )
        previous.update(space_id=activity.space_id)
    audit.record(
        "activity.updated",
        actor_id=actor.id,
        target_type="activity",
        target_id=activity.id,
        metadata={"fields": sorted(changes)},
    )
    return activity


def ensure_sessions(activity: Activity, school: School) -> int:
    """Create the weekly sessions (school weekdays x active time slots) that are missing."""
    existing = set(activity.sessions.values_list("weekday", "time_slot_id"))
    to_create = [
        ActivitySession(
            activity=activity,
            weekday=weekday,
            time_slot=slot,
            space_id=activity.space_id,
            instructor_id=activity.created_by_id,
        )
        for weekday in school.teaching_weekdays
        for slot in TimeSlot.objects.filter(is_active=True)
        if (weekday, slot.id) not in existing
    ]
    ActivitySession.objects.bulk_create(to_create)
    return len(to_create)


@transaction.atomic
def publish_activity(activity: Activity, *, actor: User, school: School) -> Activity:
    activity = Activity.objects.select_for_update().get(pk=activity.pk)
    if activity.status != Activity.Status.DRAFT:
        raise BusinessRuleViolation("activity.not_draft", "Only drafts can be published")
    if activity.space_id is None:
        raise BusinessRuleViolation("activity.space_required", "Assign a space first")
    activity.status = Activity.Status.PUBLISHED
    activity.published_at = timezone.now()
    activity.save()
    created = ensure_sessions(activity, school)
    audit.record(
        "activity.published",
        actor_id=actor.id,
        target_type="activity",
        target_id=activity.id,
        metadata={"sessions_created": created},
    )
    return activity


def archive_activity(activity: Activity, *, actor: User) -> Activity:
    if activity.status == Activity.Status.ARCHIVED:
        raise BusinessRuleViolation("activity.already_archived")
    activity.status = Activity.Status.ARCHIVED
    activity.archived_at = timezone.now()
    activity.save()
    audit.record(
        "activity.archived", actor_id=actor.id, target_type="activity", target_id=activity.id
    )
    return activity


def delete_activity(activity: Activity, *, actor: User) -> None:
    if activity.assignments.exists():
        raise Conflict("activity.has_assignments", "Archive the activity instead")
    try:
        with transaction.atomic():
            activity.sessions.all().delete()
            activity.delete()
    except IntegrityError:
        raise Conflict("activity.in_use") from None
    audit.record(
        "activity.deleted", actor_id=actor.id, target_type="activity", target_id=activity.id
    )


def update_session(
    session: ActivitySession, changes: dict[str, Any], *, actor: User
) -> ActivitySession:
    if changes.get("space_id") is not None:
        session.space = _resolve(Space, changes["space_id"], "space.not_found")
    if changes.get("instructor_id") is not None:
        instructor = _resolve(User, changes["instructor_id"], "user.not_found")
        if instructor.status == User.Status.DEACTIVATED:
            raise BusinessRuleViolation("user.deactivated")
        session.instructor = instructor
    if changes.get("status") is not None:
        session.status = changes["status"]
    session.save()
    audit.record(
        "session.updated",
        actor_id=actor.id,
        target_type="session",
        target_id=session.id,
        metadata={"fields": sorted(changes)},
    )
    return session


def delete_session(session: ActivitySession, *, actor: User) -> None:
    from ipa.assignments.models import Enrollment

    if Enrollment.objects.filter(session=session).exists():
        raise Conflict("session.has_enrollments", "Cancel the session instead")
    session.delete()
    audit.record("session.deleted", actor_id=actor.id, target_type="session", target_id=session.id)
