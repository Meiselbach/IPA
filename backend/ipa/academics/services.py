from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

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
    GroupMembership.objects.bulk_create(
        [GroupMembership(group=group, student_id=sid) for sid in ids - existing]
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
    deleted, _ = GroupMembership.objects.filter(group=group, student_id=student_id).delete()
    if not deleted:
        raise NotFound("group_membership.not_found")
    audit.record(
        "group.student_removed",
        actor_id=actor.id,
        target_type="group",
        target_id=group.id,
        metadata={"student_id": str(student_id)},
    )
