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
from ipa.assignments import services as assignment_services
from ipa.assignments.models import Assignment
from ipa.core.errors import ApiError
from ipa.core.owner import owner_mode
from ipa.core.security import load_principal
from ipa.core.tenancy import school_context
from ipa.scheduling import services
from ipa.scheduling.models import Booking
from ipa.schools.models import School
from tests.conftest import SchoolWorld, build_world, next_monday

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


def booking(world: SchoolWorld, slot_id: uuid.UUID) -> Callable[..., Any]:
    school = School.objects.get(pk=world.school.id)
    return lambda caller: services.create_booking(
        caller, school=school, slot_id=slot_id, date=next_monday()
    )


def test_two_bookings_at_the_same_time_only_one_wins(world: SchoolWorld) -> None:
    results = run_concurrently(
        [
            as_user(world.school.id, world.student.id, booking(world, world.weekly_slot.id)),
            as_user(world.school.id, world.student.id, booking(world, world.other_weekly_slot.id)),
        ]
    )
    successes = [r for r in results if isinstance(r, Booking)]
    failures = [r for r in results if isinstance(r, ApiError)]
    assert len(successes) == 1, results
    assert [f.code for f in failures] == ["booking.time_taken"]
    with owner_mode():
        assert (
            Booking.unscoped.filter(
                student=world.student, date=next_monday(), cancelled_at__isnull=True
            ).count()
            == 1
        )


def test_capacity_holds_under_concurrent_bookings(world: SchoolWorld) -> None:
    with owner_mode(), school_context(world.school.id):
        # Capacity is 2: one seat taken before the race, one left for two students.
        Booking.objects.create(
            student=world.student,
            slot=world.weekly_slot,
            time_slot=world.slot,
            date=next_monday(),
            booked_by=world.student,
        )
    results = run_concurrently(
        [
            as_user(world.school.id, world.other_student.id, booking(world, world.weekly_slot.id)),
            as_user(
                world.school.id, world.outsider_student.id, booking(world, world.weekly_slot.id)
            ),
        ]
    )
    assert sum(isinstance(r, Booking) for r in results) == 1, results
    assert [r.code for r in results if isinstance(r, ApiError)] == ["booking.full"]


def test_duplicate_assignment_creation_returns_one_assignment(world: SchoolWorld) -> None:
    def assign(caller: Any) -> Any:
        return assignment_services.create_assignment(
            caller, student_id=world.other_student.id, activity_id=world.activity.id
        )

    results = run_concurrently(
        [
            as_user(world.school.id, world.admin.id, assign),
            as_user(world.school.id, world.admin.id, assign),
        ]
    )
    created = [r for r in results if isinstance(r, Assignment)]
    conflicts = [r for r in results if isinstance(r, ApiError)]
    # Either both requests see the same open assignment, or the loser gets a clean conflict.
    assert len(created) + len(conflicts) == 2, results
    assert all(c.code == "assignment.duplicate" for c in conflicts)
    with owner_mode():
        assert (
            Assignment.unscoped.filter(student=world.other_student, activity=world.activity).count()
            == 1
        )
