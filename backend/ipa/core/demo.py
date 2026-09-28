"""Synthetic demo data: two fictional schools with generated identities.

Only for local development, automated tests and the synthetic-data evaluation environment.
Every name is a random combination of common first names and surnames; every email uses the
reserved ``.test`` top-level domain, so no real person or mailbox can be affected.
"""

from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass, field

from django.utils import timezone

from ipa.academics.models import AcademicYear, Group, GroupMembership, Term
from ipa.accounts.models import Role, User, UserRole
from ipa.activities.models import Activity
from ipa.activities.services import ensure_sessions
from ipa.assignments.models import Assignment, AssignmentEvent, Attendance, Enrollment
from ipa.core.permissions import RoleTemplate
from ipa.core.tenancy import school_context
from ipa.schools.models import Ambit, School, TimeSlot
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
GROUPS = ["1r A", "1r B", "2n A", "2n B"]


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
        space_list = list(spaces.values())
        for index, space in enumerate(space_list):
            SpaceTeacher.objects.create(space=space, teacher=demo.teachers[index % 6])

        groups = [
            Group.objects.create(academic_year=year, name=g, tutor=demo.tutors[i])
            for i, g in enumerate(GROUPS)
        ]
        for group in groups:
            for _ in range(6):
                full, email = _person(rng, used, domain)
                student = _user(email, full, password, [roles[RoleTemplate.STUDENT]])
                GroupMembership.objects.create(group=group, student=student)
                demo.students.append(student)

        slot = TimeSlot.objects.first()
        assert slot is not None  # noqa: S101 - created by create_school
        activities = []
        for index, (title, space_name) in enumerate(ACTIVITIES):
            owner = demo.teachers[index % len(demo.teachers)]
            space_ambit = spaces[space_name].ambit
            assert space_ambit is not None  # noqa: S101 - every demo space has an àmbit
            activity = Activity.objects.create(
                title=title,
                description=f"Proposta IPA de demostració: {title.lower()}.",
                ambit=space_ambit,
                academic_year=year,
                space=spaces[space_name],
                created_by=owner,
                status=Activity.Status.PUBLISHED,
                published_at=timezone.now(),
            )
            ensure_sessions(activity, school)
            activities.append(activity)

        monday = today - dt.timedelta(days=today.weekday())
        for s_index, student in enumerate(demo.students):
            chosen = rng.sample(activities, 3)
            for a_index, activity in enumerate(chosen):
                tutor = demo.tutors[s_index // 6]
                assignment = Assignment.objects.create(
                    student=student,
                    activity=activity,
                    assigned_by=tutor,
                    assigned_at=timezone.now() - dt.timedelta(days=30 - a_index),
                )
                AssignmentEvent.objects.create(
                    assignment=assignment, to_status="ASSIGNED", actor=tutor, reason="CREATED"
                )
                if a_index == 2 and s_index % 3 == 0:
                    assignment.status = Assignment.Status.COMPLETED
                    assignment.started_at = timezone.now() - dt.timedelta(days=25)
                    assignment.closed_at = timezone.now() - dt.timedelta(days=5)
                    assignment.save()
                    continue
                if a_index < 2:
                    weekday = (s_index + a_index * 2) % 5
                    session = activity.sessions.get(weekday=weekday, time_slot=slot)
                    enrollment = Enrollment.objects.create(
                        assignment=assignment,
                        session=session,
                        student=student,
                        activity=activity,
                        weekday=weekday,
                        time_slot=slot,
                        enrolled_by=student,
                    )
                    if a_index == 0:
                        past = monday - dt.timedelta(days=7) + dt.timedelta(days=weekday)
                        Attendance.objects.create(
                            enrollment=enrollment,
                            date=past,
                            kind=Attendance.Kind.CLASS,
                            recorded_by=activity.created_by,
                        )
                        assignment.status = Assignment.Status.IN_PROGRESS
                        assignment.started_at = timezone.now() - dt.timedelta(days=7)
                        assignment.save()
                        AssignmentEvent.objects.create(
                            assignment=assignment,
                            from_status="ASSIGNED",
                            to_status="IN_PROGRESS",
                            actor=activity.created_by,
                            reason="ATTENDANCE",
                        )
    return demo
