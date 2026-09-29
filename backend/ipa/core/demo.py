"""Synthetic demo data: two fictional schools with generated identities.

Only for local development, automated tests and the synthetic-data evaluation environment.
Every name is a random combination of common first names and surnames; every email uses the
reserved ``.test`` top-level domain, so no real person or mailbox can be affected.
"""

from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass, field
from typing import Any

from django.utils import timezone

from ipa.academics.models import AcademicYear, Group, GroupMembership, Term
from ipa.accounts.models import Role, User, UserRole
from ipa.activities.models import Activity
from ipa.activities.services import ensure_a_la_carta
from ipa.assignments.models import Assignment, AssignmentEvent
from ipa.core.permissions import RoleTemplate
from ipa.core.tenancy import school_context
from ipa.scheduling.models import Booking, SlotOverride, SpaceClosure, WeeklySlot, slot_minutes
from ipa.scheduling.services import generate_default_slots
from ipa.schools.models import Ambit, School
from ipa.schools.services import create_school
from ipa.spaces.models import Space, SpaceTeacher

FIRST_NAMES = [
    "Aina",
    "Arnau",
    "Berta",
    "Biel",
    "Carla",
    "Dani",
    "Elna",
    "Èric",
    "Fiona",
    "Gerard",
    "Hugo",
    "Iris",
    "Joel",
    "Júlia",
    "Lluc",
    "Mar",
    "Martí",
    "Nadia",
    "Nil",
    "Noa",
    "Oriol",
    "Paula",
    "Pol",
    "Queralt",
    "Rita",
    "Sergi",
    "Sira",
    "Tomàs",
    "Vera",
    "Xavi",
]
SURNAMES = [
    "Albà",
    "Bosch",
    "Casals",
    "Duran",
    "Estrada",
    "Fabra",
    "Garriga",
    "Homs",
    "Iglesias",
    "Jové",
    "Llorens",
    "Marimon",
    "Nadal",
    "Oliveras",
    "Pujadas",
    "Queralt",
    "Rovira",
    "Sabaté",
    "Tarrés",
    "Umbert",
    "Vallès",
    "Xirau",
]
SPACES = [
    ("Aula 1.1", "Àmbit social", "Aula", 25),
    ("Aula d'idiomes", "Àmbit lingüístic", "Aula", 20),
    ("Laboratori", "Àmbit científic-tecnològic", "Laboratori", 20),
    ("Taller de tecnologia", "Àmbit científic-tecnològic", "Taller", 18),
    ("Taller d'art", "Àmbit artístic", "Taller", 18),
    ("Aula de música", "Àmbit artístic", "Aula", 20),
    ("Aula de matemàtiques", "Àmbit matemàtic", "Aula", 25),
    ("Biblioteca", "Àmbit lingüístic", "Biblioteca", 25),
]
ACTIVITIES = [
    ("Robòtica educativa", "Taller de tecnologia"),
    ("Club de lectura", "Biblioteca"),
    ("Experiments de química", "Laboratori"),
    ("Còmic i il·lustració", "Taller d'art"),
    ("Debat i oratòria", "Aula 1.1"),
    ("Conversa en anglès", "Aula d'idiomes"),
    ("Reptes matemàtics", "Aula de matemàtiques"),
    ("Composició musical", "Aula de música"),
    ("Periodisme escolar", "Biblioteca"),
    ("Programació de videojocs", "Taller de tecnologia"),
]
GROUPS = [("1r A", "1r ESO"), ("1r B", "1r ESO"), ("2n A", "2n ESO"), ("2n B", "2n ESO")]


@dataclass
class DemoSchool:
    school: School
    admin: User
    teachers: list[User] = field(default_factory=list)
    tutors: list[User] = field(default_factory=list)
    students: list[User] = field(default_factory=list)


def current_year_bounds(today: dt.date) -> tuple[dt.date, dt.date]:
    start_year = today.year if today.month >= 8 else today.year - 1
    return dt.date(start_year, 9, 1), dt.date(start_year + 1, 6, 30)


def _person(rng: random.Random, used: set[str], domain: str) -> tuple[str, str]:
    while True:
        first = rng.choice(FIRST_NAMES)
        last1, last2 = rng.sample(SURNAMES, 2)
        full = f"{first} {last1} {last2}"
        local = f"{first}.{last1}".lower()
        local = local.translate(str.maketrans("àèéíòóúïüç·' ", "aeeioouiuc---"))
        email = f"{local}@{domain}"
        if email not in used:
            used.add(email)
            return full, email


def _user(email: str, name: str, password: str, roles: list[Role]) -> User:
    user = User(email=email, full_name=name, status=User.Status.ACTIVE, activated_at=timezone.now())
    user.set_password(password)
    user.save()
    UserRole.objects.bulk_create([UserRole(user=user, role=role) for role in roles])
    return user


def build_demo_school(slug: str, name: str, *, seed: int, password: str) -> DemoSchool:
    rng = random.Random(seed)  # noqa: S311 - synthetic data, not security relevant
    school = create_school(slug=slug, name=name)
    domain = f"{slug}.test"
    used: set[str] = set()
    today = timezone.localdate()
    with school_context(school.id):
        roles = {r.code: r for r in Role.objects.all()}
        admin = _user(
            f"admin@{domain}",
            "Administració del centre",
            password,
            [roles[RoleTemplate.SCHOOL_ADMIN]],
        )
        demo = DemoSchool(school=school, admin=admin)

        start, end = current_year_bounds(today)
        previous = AcademicYear.objects.create(
            name=f"{start.year - 1}-{start.year}",
            start_date=start.replace(year=start.year - 1),
            end_date=end.replace(year=end.year - 1),
        )
        year = AcademicYear.objects.create(
            name=f"{start.year}-{end.year}", start_date=start, end_date=end, is_current=True
        )
        for y in (previous, year):
            s = y.start_date.year
            Term.objects.bulk_create(
                [
                    Term(
                        academic_year=y,
                        name="1r trimestre",
                        ordinal=1,
                        start_date=dt.date(s, 9, 1),
                        end_date=dt.date(s, 12, 22),
                    ),
                    Term(
                        academic_year=y,
                        name="2n trimestre",
                        ordinal=2,
                        start_date=dt.date(s + 1, 1, 8),
                        end_date=dt.date(s + 1, 3, 27),
                    ),
                    Term(
                        academic_year=y,
                        name="3r trimestre",
                        ordinal=3,
                        start_date=dt.date(s + 1, 4, 7),
                        end_date=dt.date(s + 1, 6, 30),
                    ),
                ]
            )

        ambits = {a.name: a for a in Ambit.objects.all()}
        spaces = {}
        for position, (space_name, ambit_name, kind, capacity) in enumerate(SPACES):
            spaces[space_name] = Space.objects.create(
                name=space_name,
                ambit=ambits[ambit_name],
                kind=kind,
                capacity=capacity,
                location="Planta baixa" if position < 4 else "Primer pis",
                position=position,
            )

        for index in range(6):
            full, email = _person(rng, used, domain)
            teacher_roles = [roles[RoleTemplate.TEACHER]]
            if index < 4:
                teacher_roles.append(roles[RoleTemplate.TUTOR])
            teacher = _user(email, full, password, teacher_roles)
            demo.teachers.append(teacher)
            if index < 4:
                demo.tutors.append(teacher)
        for index, space in enumerate(spaces.values()):
            SpaceTeacher.objects.create(space=space, teacher=demo.teachers[index % 6])

        groups = [
            Group.objects.create(academic_year=year, name=g, level=level, tutor=demo.tutors[i])
            for i, (g, level) in enumerate(GROUPS)
        ]
        for g_index, group in enumerate(groups):
            for s_index in range(6):
                full, email = _person(rng, used, domain)
                student = _user(email, full, password, [roles[RoleTemplate.STUDENT]])
                # Synthetic IDALU-like identifier (not a real one: it starts with 99).
                student.idalu = f"99{seed:03d}{g_index}{s_index:04d}"
                student.save(update_fields=["idalu"])
                GroupMembership.objects.create(group=group, student=student, joined_on=start)
                demo.students.append(student)

        activities = []
        for index, (title, space_name) in enumerate(ACTIVITIES):
            owner = demo.teachers[index % len(demo.teachers)]
            space = spaces[space_name]
            assert space.ambit is not None  # noqa: S101 - every demo space has an àmbit
            activities.append(
                Activity.objects.create(
                    title=title,
                    description=f"Proposta IPA de demostració: {title.lower()}.",
                    ambit=space.ambit,
                    academic_year=year,
                    space=space,
                    created_by=owner,
                    status=Activity.Status.IN_PROGRESS,
                    proposed_at=timezone.now(),
                    started_at=timezone.now(),
                )
            )
        # One presented and one draft proposal, to try the teacher workflow.
        lab = spaces["Laboratori"]
        library = spaces["Biblioteca"]
        assert lab.ambit is not None  # noqa: S101
        assert library.ambit is not None  # noqa: S101
        Activity.objects.create(
            title="Hort escolar",
            ambit=lab.ambit,
            academic_year=year,
            space=lab,
            created_by=demo.teachers[2],
            status=Activity.Status.PROPOSED,
            proposed_at=timezone.now(),
        )
        Activity.objects.create(
            title="Ràdio de l’institut",
            ambit=library.ambit,
            academic_year=year,
            created_by=demo.teachers[1],
        )
        ensure_a_la_carta(year, created_by=admin)
        generate_default_slots(year, school=school, actor=admin)
        _demo_bookings(demo, rng, year=year, activities=activities, today=today)
    return demo


def _demo_bookings(
    demo: DemoSchool,
    rng: random.Random,
    *,
    year: AcademicYear,
    activities: list[Activity],
    today: dt.date,
) -> None:
    """Attended sessions in the past two weeks, open bookings next week, one closure and one
    substitution (so every screen has something to show)."""
    monday = today - dt.timedelta(days=today.weekday())
    next_monday = monday + dt.timedelta(days=7)
    slots: dict[tuple[int, Any], WeeklySlot] = {
        (s.weekday, s.space_id): s
        for s in WeeklySlot.objects.filter(academic_year=year).select_related("time_slot")
    }
    weekdays = sorted({w for w, _ in slots})
    for s_index, student in enumerate(demo.students):
        chosen = rng.sample(activities, 2)
        for a_index, activity in enumerate(chosen):
            assignment = Assignment.objects.create(
                student=student,
                activity=activity,
                assigned_by=activity.created_by,
                assigned_at=timezone.now() - dt.timedelta(days=20 - a_index),
            )
            AssignmentEvent.objects.create(
                assignment=assignment,
                to_status=Assignment.Status.IN_PROGRESS,
                actor=activity.created_by,
                reason=AssignmentEvent.Reason.CREATED,
            )
            weekday = weekdays[(s_index + a_index) % len(weekdays)]
            slot = slots.get((weekday, activity.space_id))
            if slot is None:
                continue
            for weeks_ago in (2, 1):
                date = monday - dt.timedelta(days=7 * weeks_ago) + dt.timedelta(days=weekday)
                if not (year.start_date <= date < today):
                    continue
                when = timezone.make_aware(dt.datetime.combine(date, slot.time_slot.end_time))
                Booking.objects.create(
                    student=student,
                    slot=slot,
                    time_slot=slot.time_slot,
                    date=date,
                    assignment=assignment,
                    booked_by=student,
                    attended_at=when,
                    attendance_by=slot.teacher,
                    minutes=slot_minutes(slot.time_slot.start_time, slot.time_slot.end_time),
                )
                assignment.started_at = assignment.started_at or when
            if a_index == 1 and s_index % 4 == 0 and assignment.started_at:
                assignment.status = Assignment.Status.COMPLETED
                assignment.closed_at = timezone.now() - dt.timedelta(days=1)
                assignment.closed_by = activity.created_by
            assignment.save()
        # Next week: one booking with the open proposal, one still to decide.
        first = chosen[0]
        weekday = weekdays[s_index % len(weekdays)]
        slot = slots.get((weekday, first.space_id))
        if slot is not None:
            Booking.objects.create(
                student=student,
                slot=slot,
                time_slot=slot.time_slot,
                date=next_monday + dt.timedelta(days=weekday),
                assignment=Assignment.objects.get(student=student, activity=first),
                booked_by=student,
            )
        if s_index % 3 == 0:
            other_day = weekdays[(s_index + 1) % len(weekdays)]
            if other_day != weekday or slot is None:
                options = [s for (w, _), s in slots.items() if w == other_day]
                pending = options[s_index % len(options)]
                Booking.objects.create(
                    student=student,
                    slot=pending,
                    time_slot=pending.time_slot,
                    date=next_monday + dt.timedelta(days=other_day),
                    booked_by=student,
                )
    ordered = sorted(slots.values(), key=lambda s: (s.weekday, s.space.position))
    if len(ordered) > 2:
        closed = ordered[-1]
        SpaceClosure.objects.create(
            space_id=closed.space_id,
            date=monday + dt.timedelta(days=14 + closed.weekday),
            time_slot=closed.time_slot,
            reason="Manteniment programat",
            created_by=demo.admin,
        )
        substituted = ordered[0]
        SlotOverride.objects.create(
            slot=substituted,
            date=next_monday + dt.timedelta(days=substituted.weekday),
            substitute=demo.teachers[-1],
            reason="Substitució de demostració",
            created_by=demo.admin,
        )
