"""Shared fixtures: two small synthetic schools and authenticated API clients.

Test data is built as the owner role (like platform commands); every HTTP request made by
the tests runs under the least-privilege role ``ipa_app`` with Row-Level Security active,
exactly as in production (see DB_SESSION_ROLE).
"""

from __future__ import annotations

import datetime as dt
import json
import time
from dataclasses import dataclass, field
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from ipa.academics.models import AcademicYear, Group, GroupMembership, Term
from ipa.accounts.models import Role, User, UserRole
from ipa.activities.models import Activity
from ipa.activities.services import ensure_a_la_carta
from ipa.assignments.models import Assignment, AssignmentEvent
from ipa.core.middleware import SESSION_AUTH_AT_KEY, SESSION_SCHOOL_KEY
from ipa.core.owner import owner_mode
from ipa.core.permissions import RoleTemplate
from ipa.core.tenancy import school_context
from ipa.notifications.models import Notification
from ipa.scheduling.models import Booking, WeeklySlot
from ipa.schools.models import Ambit, School, TimeSlot
from ipa.schools.services import create_school
from ipa.spaces.models import Space, SpaceTeacher

PASSWORD = "Correct-Horse-Battery-42"


@dataclass
class SchoolWorld:
    school: School
    admin: User
    teacher: User
    other_teacher: User
    tutor: User
    student: User
    other_student: User
    outsider_student: User  # not in the tutor's group, no taught activities
    year: AcademicYear
    term: Term
    group: Group
    other_group: Group
    slot: TimeSlot
    ambit: Ambit
    space: Space
    other_space: Space
    weekly_slot: WeeklySlot  # Monday, `space`, taught by `teacher`
    other_weekly_slot: WeeklySlot  # Monday, `other_space`, taught by `other_teacher`
    activity: Activity
    other_activity: Activity
    draft: Activity
    a_la_carta: Activity
    assignment: Assignment
    other_assignment: Assignment
    booking: Booking  # `student` in `weekly_slot` last Monday, with `assignment`
    notification: Notification
    roles: dict[str, Role] = field(default_factory=dict)


def _user(email: str, name: str, roles: list[Role], status: str = User.Status.ACTIVE) -> User:
    user = User(email=email, full_name=name, status=status)
    if status == User.Status.ACTIVE:
        user.set_password(PASSWORD)
        user.activated_at = timezone.now()
    else:
        user.set_unusable_password()
    user.save()
    UserRole.objects.bulk_create([UserRole(user=user, role=r) for r in roles])
    return user


def build_world(slug: str) -> SchoolWorld:
    school = create_school(slug=slug, name=f"Escola {slug}")
    domain = f"{slug}.test"
    today = timezone.localdate()
    with school_context(school.id):
        roles = {r.code: r for r in Role.objects.all()}
        admin = _user(f"admin@{domain}", "Admin Prova", [roles[RoleTemplate.SCHOOL_ADMIN]])
        teacher = _user(f"docent@{domain}", "Docent Prova", [roles[RoleTemplate.TEACHER]])
        other_teacher = _user(f"docent2@{domain}", "Docent Altre", [roles[RoleTemplate.TEACHER]])
        tutor = _user(
            f"tutor@{domain}",
            "Tutor Prova",
            [roles[RoleTemplate.TUTOR], roles[RoleTemplate.TEACHER]],
        )
        student = _user(f"alumne@{domain}", "Alumne Prova", [roles[RoleTemplate.STUDENT]])
        other_student = _user(f"alumne2@{domain}", "Alumne Dos", [roles[RoleTemplate.STUDENT]])
        outsider = _user(f"alumne3@{domain}", "Alumne Tres", [roles[RoleTemplate.STUDENT]])

        year = AcademicYear.objects.create(
            name="Curs actual",
            start_date=today - dt.timedelta(days=200),
            end_date=today + dt.timedelta(days=200),
            is_current=True,
        )
        term = Term.objects.create(
            academic_year=year,
            name="T1",
            ordinal=1,
            start_date=today - dt.timedelta(days=60),
            end_date=today + dt.timedelta(days=30),
        )
        group = Group.objects.create(academic_year=year, name="1r A", level="1r ESO", tutor=tutor)
        other_group = Group.objects.create(academic_year=year, name="1r B", level="1r ESO")
        GroupMembership.objects.create(group=group, student=student)
        GroupMembership.objects.create(group=group, student=other_student)
        GroupMembership.objects.create(group=other_group, student=outsider)

        slot = TimeSlot.objects.get()
        ambit = Ambit.objects.order_by("position").first()
        assert ambit is not None
        space = Space.objects.create(name="Laboratori", ambit=ambit, capacity=2)
        other_space = Space.objects.create(name="Biblioteca", ambit=ambit, capacity=20)
        SpaceTeacher.objects.create(space=space, teacher=teacher)
        SpaceTeacher.objects.create(space=other_space, teacher=other_teacher)
        weekly_slot = WeeklySlot.objects.create(
            academic_year=year, weekday=0, time_slot=slot, space=space, teacher=teacher
        )
        other_weekly_slot = WeeklySlot.objects.create(
            academic_year=year, weekday=0, time_slot=slot, space=other_space, teacher=other_teacher
        )

        def published(title: str, where: Space, owner: User) -> Activity:
            return Activity.objects.create(
                title=title,
                ambit=ambit,
                academic_year=year,
                space=where,
                created_by=owner,
                status=Activity.Status.IN_PROGRESS,
                proposed_at=timezone.now(),
                started_at=timezone.now(),
            )

        activity = published("Robòtica", space, teacher)
        other_activity = published("Club de lectura", other_space, other_teacher)
        draft = Activity.objects.create(
            title="Esborrany", ambit=ambit, academic_year=year, space=space, created_by=teacher
        )
        assignment = Assignment.objects.create(
            student=student, activity=activity, assigned_by=tutor, notes="Observació interna"
        )
        AssignmentEvent.objects.create(
            assignment=assignment, to_status="IN_PROGRESS", actor=tutor, reason="CREATED"
        )
        a_la_carta = next(
            a for a in ensure_a_la_carta(year, created_by=admin) if a.ambit_id == ambit.id
        )
        other_assignment = Assignment.objects.create(
            student=outsider, activity=other_activity, assigned_by=admin
        )
        booking = Booking.objects.create(
            student=student,
            slot=weekly_slot,
            time_slot=slot,
            date=last_monday(),
            assignment=assignment,
            booked_by=student,
        )
        notification = Notification.objects.create(
            user=student, type="ASSIGNMENT_CREATED", params={"activity_title": "Robòtica"}
        )
    return SchoolWorld(
        school=school,
        admin=admin,
        teacher=teacher,
        other_teacher=other_teacher,
        tutor=tutor,
        student=student,
        other_student=other_student,
        outsider_student=outsider,
        year=year,
        term=term,
        group=group,
        other_group=other_group,
        slot=slot,
        ambit=ambit,
        space=space,
        other_space=other_space,
        weekly_slot=weekly_slot,
        other_weekly_slot=other_weekly_slot,
        activity=activity,
        other_activity=other_activity,
        draft=draft,
        a_la_carta=a_la_carta,
        assignment=assignment,
        other_assignment=other_assignment,
        booking=booking,
        notification=notification,
        roles=roles,
    )


@pytest.fixture
def world_a(db: Any) -> SchoolWorld:
    with owner_mode():
        return build_world("escola-a")


@pytest.fixture
def world_b(db: Any) -> SchoolWorld:
    with owner_mode():
        return build_world("escola-b")


class ApiClient:
    """Django test client speaking JSON to /api/v1 as a given user."""

    def __init__(self, user: User | None = None, *, enforce_csrf: bool = False) -> None:
        self.client = Client(enforce_csrf_checks=enforce_csrf)
        self.user = user
        if user is not None:
            self.client.force_login(user, backend="ipa.accounts.backends.SchoolEmailBackend")
            session = self.client.session
            session[SESSION_SCHOOL_KEY] = str(user.school_id)
            session[SESSION_AUTH_AT_KEY] = time.time()
            session.save()

    def _call(self, method: str, path: str, data: Any = None, **extra: Any) -> Any:
        url = path if path.startswith("/") else f"/api/v1/{path}"
        kwargs: dict[str, Any] = {"content_type": "application/json"}
        if data is not None:
            kwargs["data"] = json.dumps(data, default=str)
        return getattr(self.client, method)(url, **kwargs, **extra)

    def get(self, path: str, **params: Any) -> Any:
        url = path if path.startswith("/") else f"/api/v1/{path}"
        return self.client.get(url, params)

    def post(self, path: str, data: Any = None) -> Any:
        return self._call("post", path, data if data is not None else {})

    def patch(self, path: str, data: Any) -> Any:
        return self._call("patch", path, data)

    def put(self, path: str, data: Any) -> Any:
        return self._call("put", path, data)

    def delete(self, path: str) -> Any:
        return self._call("delete", path)


@pytest.fixture
def as_user() -> Any:
    return ApiClient


def last_monday() -> dt.date:
    today = timezone.localdate()
    return today - dt.timedelta(days=today.weekday() + 7)


def next_monday() -> dt.date:
    today = timezone.localdate()
    return today + dt.timedelta(days=7 - today.weekday())
