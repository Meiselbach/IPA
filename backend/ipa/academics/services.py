from __future__ import annotations

import datetime as dt
import re
import uuid
from collections.abc import Iterable
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from ipa.academics.models import AcademicYear, Group, GroupMembership, Term
from ipa.accounts.models import User
from ipa.accounts.selectors import students
from ipa.audit import services as audit
from ipa.core.errors import BusinessRuleViolation, Conflict, NotFound


def _save(instance: Any, conflict_code: str) -> Any:
    try:
        with transaction.atomic():
            instance.full_clean(exclude=["school"])
            instance.save()
    except IntegrityError:
        raise Conflict(conflict_code) from None
    return instance


def save_academic_year(year: AcademicYear, *, actor: User) -> AcademicYear:
    if year.end_date <= year.start_date:
        raise BusinessRuleViolation("academic_year.dates_invalid")
    created = year._state.adding
    if year.is_current:
        AcademicYear.objects.exclude(pk=year.pk).filter(is_current=True).update(is_current=False)
    _save(year, "academic_year.duplicate_name")
    if created:
        from ipa.activities.services import ensure_a_la_carta

        ensure_a_la_carta(year, created_by=actor)
    audit.record(
        "academic_year.created" if created else "academic_year.updated",
        actor_id=actor.id,
        target_type="academic_year",
        target_id=year.id,
    )
    return year


def make_current(year: AcademicYear, *, actor: User) -> AcademicYear:
    AcademicYear.objects.filter(is_current=True).exclude(pk=year.pk).update(is_current=False)
    year.is_current = True
    year.save(update_fields=["is_current", "updated_at"])
    audit.record(
        "academic_year.made_current",
        actor_id=actor.id,
        target_type="academic_year",
        target_id=year.id,
    )
    return year


def delete_protected(instance: Any, code: str, *, actor: User, target_type: str) -> None:
    try:
        with transaction.atomic():
            instance.delete()
    except ProtectedError:
        raise Conflict(code) from None
    audit.record(
        f"{target_type}.deleted", actor_id=actor.id, target_type=target_type, target_id=instance.pk
    )


def save_term(term: Term, *, actor: User) -> Term:
    year = term.academic_year
    if term.end_date < term.start_date:
        raise BusinessRuleViolation("term.dates_invalid")
    if term.start_date < year.start_date or term.end_date > year.end_date:
        raise BusinessRuleViolation("term.outside_academic_year")
    overlapping = Term.objects.filter(
        academic_year=year, start_date__lte=term.end_date, end_date__gte=term.start_date
    ).exclude(pk=term.pk)
    if overlapping.exists():
        raise BusinessRuleViolation("term.overlaps")
    _save(term, "term.duplicate_ordinal")
    audit.record("term.saved", actor_id=actor.id, target_type="term", target_id=term.id)
    return term


def save_group(group: Group, *, actor: User) -> Group:
    if (
        group.tutor_id
        and not User.objects.filter(
            pk=group.tutor_id, status__in=[User.Status.ACTIVE, User.Status.INVITED]
        ).exists()
    ):
        raise NotFound("user.not_found", "Tutor not found")
    created = group._state.adding
    _save(group, "group.duplicate_name")
    audit.record(
        "group.created" if created else "group.updated",
        actor_id=actor.id,
        target_type="group",
        target_id=group.id,
    )
    return group


def add_students_to_group(
    group_id: uuid.UUID, student_ids: Iterable[uuid.UUID], *, actor: User
) -> Group:
    group = Group.objects.filter(pk=group_id).first()
    if group is None:
        raise NotFound("group.not_found")
    ids = set(student_ids)
    valid = set(students().filter(pk__in=ids).values_list("id", flat=True))
    if valid != ids:
        raise BusinessRuleViolation("group.only_students", "Only students can join a group")
    existing = set(
        GroupMembership.objects.filter(group=group, student_id__in=ids).values_list(
            "student_id", flat=True
        )
    )
    today = timezone.localdate()
    # A student belongs to one group per academic year: joining another group of the same
    # year closes the previous membership (history is kept with ``left_on``).
    GroupMembership.objects.filter(
        student_id__in=ids, group__academic_year_id=group.academic_year_id, left_on__isnull=True
    ).exclude(group=group).update(left_on=today)
    GroupMembership.objects.filter(group=group, student_id__in=existing).update(
        left_on=None, joined_on=today
    )
    GroupMembership.objects.bulk_create(
        [GroupMembership(group=group, student_id=sid, joined_on=today) for sid in ids - existing]
    )
    audit.record(
        "group.students_added",
        actor_id=actor.id,
        target_type="group",
        target_id=group.id,
        metadata={"student_ids": sorted(str(i) for i in ids)},
    )
    return group


def remove_student_from_group(group: Group, student_id: uuid.UUID, *, actor: User) -> None:
    """The student leaves the group; the membership row stays as history (``left_on``)."""
    updated = GroupMembership.objects.filter(
        group=group, student_id=student_id, left_on__isnull=True
    ).update(left_on=timezone.localdate())
    if not updated:
        raise NotFound("group_membership.not_found")
    audit.record(
        "group.student_removed",
        actor_id=actor.id,
        target_type="group",
        target_id=group.id,
        metadata={"student_id": str(student_id)},
    )


# ------------------------------------------------------------------ students


def update_student(student: User, changes: dict[str, Any], *, actor: User) -> User:
    """Academic data a tutor or the administration may change (reference "updateAcademic")."""
    if changes.get("full_name") is not None:
        student.full_name = changes["full_name"].strip()
    if changes.get("idalu") is not None:
        student.idalu = changes["idalu"].strip()
    if changes.get("active") is not None:
        if changes["active"] and student.status == User.Status.DEACTIVATED:
            student.status = User.Status.ACTIVE if student.activated_at else User.Status.INVITED
            student.deactivated_at = None
        elif not changes["active"] and student.status != User.Status.DEACTIVATED:
            # Withdrawal ("baixa"): the account stops working, history is kept.
            student.status = User.Status.DEACTIVATED
            student.deactivated_at = timezone.now()
            student.security_stamp = uuid.uuid4()
    try:
        with transaction.atomic():
            student.save()
    except IntegrityError:
        raise Conflict("user.idalu_taken", "Another student has this IDALU") from None
    audit.record(
        "student.updated",
        actor_id=actor.id,
        target_type="user",
        target_id=student.id,
        metadata={"fields": sorted(changes)},
    )
    return student


# ------------------------------------------------------------------ promotion

_ORDINALS = {1: "1r", 2: "2n", 3: "3r", 4: "4t"}


def next_level(level: str) -> str | None:
    """ "1r ESO" -> "2n ESO" ... "4t ESO" -> None (finishes). Unknown formats stay unchanged."""
    match = re.search(r"([1-9])(r|n|t|º|o|er|nd|rd|th)?", level)
    if not match:
        return level
    current = int(match.group(1))
    if current >= 4:
        return None
    return level[: match.start()] + _ORDINALS[current + 1] + level[match.end() :]


def _promoted_name(name: str, old_level: str, new_level: str) -> str:
    """ "1r A" in level "1r ESO" -> "2n A"; other names get the new level as prefix."""
    old_prefix = old_level.split(maxsplit=1)[0]
    new_prefix = new_level.split(maxsplit=1)[0]
    if name.startswith(old_prefix):
        return new_prefix + name[len(old_prefix) :]
    return f"{new_prefix} {name}"


@transaction.atomic
def promote(
    source: AcademicYear,
    *,
    name: str,
    start_date: dt.date,
    end_date: dt.date,
    excluded_student_ids: Iterable[uuid.UUID],
    tutor_by_group: dict[uuid.UUID, uuid.UUID],
    actor: User,
) -> dict[str, object]:
    """Close a year and open the next one (reference "Tancar el curs i promocionar").

    Copies the weekly room timetable and creates the A la carta proposals, creates the
    next-level groups, moves every active student, finishes 4t ESO and withdraws the
    students marked as exceptions. History of the closed year is kept untouched.
    """
    from ipa.scheduling.models import WeeklySlot

    if end_date <= start_date or start_date <= source.start_date:
        raise BusinessRuleViolation("academic_year.dates_invalid")
    excluded = set(excluded_student_ids)
    target = save_academic_year(
        AcademicYear(name=name, start_date=start_date, end_date=end_date, is_current=True),
        actor=actor,
    )
    WeeklySlot.objects.bulk_create(
        [
            WeeklySlot(
                academic_year=target,
                weekday=slot.weekday,
                time_slot_id=slot.time_slot_id,
                space_id=slot.space_id,
                teacher_id=slot.teacher_id,
                is_active=slot.is_active,
            )
            for slot in WeeklySlot.objects.filter(academic_year=source)
        ]
    )
    closing_day = min(source.end_date, start_date - dt.timedelta(days=1))
    promoted = finished = withdrawn = 0
    groups_created: list[Group] = []
    for group in Group.objects.filter(academic_year=source).order_by("level", "name"):
        members = list(
            GroupMembership.objects.filter(group=group, left_on__isnull=True).select_related(
                "student"
            )
        )
        GroupMembership.objects.filter(group=group, left_on__isnull=True).update(
            left_on=closing_day
        )
        moving = [
            m.student
            for m in members
            if m.student_id not in excluded and m.student.status != User.Status.DEACTIVATED
        ]
        level = next_level(group.level) if group.level else ""
        if level is None:
            finished += len(moving)
            continue
        new_group = Group.objects.create(
            academic_year=target,
            name=_promoted_name(group.name, group.level, level) if group.level else group.name,
            level=level,
            tutor_id=tutor_by_group.get(group.id, group.tutor_id),
        )
        groups_created.append(new_group)
        GroupMembership.objects.bulk_create(
            [GroupMembership(group=new_group, student=s, joined_on=start_date) for s in moving]
        )
        promoted += len(moving)
    for student in User.objects.filter(pk__in=excluded).exclude(status=User.Status.DEACTIVATED):
        update_student(student, {"active": False}, actor=actor)
        withdrawn += 1
    audit.record(
        "academic_year.promoted",
        actor_id=actor.id,
        target_type="academic_year",
        target_id=target.id,
        metadata={"from": str(source.id), "promoted": promoted, "finished": finished},
    )
    return {
        "academic_year": target,
        "groups": groups_created,
        "promoted_students": promoted,
        "finished_students": finished,
        "withdrawn_students": withdrawn,
    }
