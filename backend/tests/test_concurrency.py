"""Races that the reference application did not handle (check-then-insert without locking).

Each worker runs in its own thread with its own database connection and commits for real,
under the least-privilege role, like concurrent web requests.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db import connection

from ipa.accounts.models import User
from ipa.assignments import services
from ipa.assignments.models import Assignment, Enrollment
from ipa.core.errors import ApiError
from ipa.core.owner import owner_mode
from ipa.core.security import load_principal
from ipa.core.tenancy import school_context
from ipa.schools.models import School
from tests.conftest import SchoolWorld, build_world

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.concurrency]


def run_concurrently(workers: list[Callable[[], Any]]) -> list[object]:
    barrier = threading.Barrier(len(workers))
    results: list[object] = [None] * len(workers)

    def target(index: int, work: Callable[[], Any]) -> None:
        try:
            barrier.wait(timeout=10)
            results[index] = work()
        except Exception as error:
            results[index] = error
        finally:
            connection.close()

    threads = [threading.Thread(target=target, args=(i, w)) for i, w in enumerate(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return results


@pytest.fixture
def world() -> SchoolWorld:
    with owner_mode():
        return build_world("escola-concurrent")


def as_user(
    school_id: uuid.UUID, user_id: uuid.UUID, work: Callable[..., Any]
) -> Callable[[], Any]:
    def run() -> Any:
        with school_context(school_id):
            user = User.objects.get(pk=user_id)
            return work(load_principal(user))

    return run


def test_two_placements_in_same_slot_only_one_wins(world: SchoolWorld) -> None:
    school_id = world.school.id
    with owner_mode(), school_context(school_id):
        # Free Monday and create a second open assignment for the same student.
        Enrollment.objects.filter(pk=world.enrollment.pk).delete()
        second = Assignment.objects.create(
            student=world.student, activity=world.other_activity, assigned_by=world.admin
        )
    school = School.objects.get(pk=school_id)

    def placing(assignment_id: uuid.UUID) -> Callable[..., Any]:
        return lambda caller: services.place(
            caller,
            school=school,
            assignment_id=assignment_id,
            weekday=0,
            time_slot_id=world.slot.id,
        )

    results = run_concurrently(
        [
            as_user(school_id, world.student.id, placing(world.assignment.id)),
            as_user(school_id, world.student.id, placing(second.id)),
        ]
    )
    successes = [r for r in results if isinstance(r, Enrollment)]
    failures = [r for r in results if isinstance(r, ApiError)]
    assert len(successes) == 1, results
    assert len(failures) == 1
    assert failures[0].code == "enrollment.slot_taken"
    with owner_mode():
        assert (
            Enrollment.unscoped.filter(
                student=world.student, weekday=0, removed_at__isnull=True
            ).count()
            == 1
        )


def test_duplicate_assignment_creation_only_one_wins(world: SchoolWorld) -> None:
    school_id = world.school.id

    def assign(caller: Any) -> Any:
        return services.create_assignment(
            caller, student_id=world.other_student.id, activity_id=world.activity.id
        )

    results = run_concurrently(
        [
            as_user(school_id, world.admin.id, assign),
            as_user(school_id, world.tutor.id, assign),
        ]
    )
    created = [r for r in results if isinstance(r, Assignment)]
    conflicts = [r for r in results if isinstance(r, ApiError)]
    assert len(created) == 1, results
    assert len(conflicts) == 1
    assert conflicts[0].code == "assignment.duplicate"


def test_capacity_holds_under_concurrent_placements(world: SchoolWorld) -> None:
    school_id = world.school.id
    with owner_mode():
        School.objects.filter(pk=school_id).update(enforce_capacity=True)
        with school_context(school_id):
            # Capacity is 2 and one student is already placed on Monday: one seat left.
            other = Assignment.objects.create(
                student=world.other_student, activity=world.activity, assigned_by=world.admin
            )
            outsider = Assignment.objects.create(
                student=world.outsider_student, activity=world.activity, assigned_by=world.admin
            )
    school = School.objects.get(pk=school_id)

    def placing(assignment_id: uuid.UUID) -> Callable[..., Any]:
        return lambda caller: services.place(
            caller,
            school=school,
            assignment_id=assignment_id,
            weekday=0,
            time_slot_id=world.slot.id,
        )

    results = run_concurrently(
        [
            as_user(school_id, world.other_student.id, placing(other.id)),
            as_user(school_id, world.outsider_student.id, placing(outsider.id)),
        ]
    )
    assert sum(isinstance(r, Enrollment) for r in results) == 1, results
    assert [r.code for r in results if isinstance(r, ApiError)] == ["enrollment.session_full"]
