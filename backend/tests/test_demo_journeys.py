"""End-to-end journeys on the two synthetic demo schools (what `seed_demo` creates).

Every role signs in with the real login endpoint and walks its main workflow; each step
also checks that nothing from the other demo school is visible.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from ipa.assignments.models import Assignment
from ipa.core.demo import DemoSchool, build_demo_school
from ipa.core.management.commands.seed_demo import DEMO_SCHOOLS
from ipa.core.owner import owner_mode
from ipa.core.tenancy import school_context
from tests.conftest import ApiClient

# Synthetic password used only inside this test database.
DEMO_PASSWORD = "Synthetic-Journey-Pass-42"


@pytest.fixture
def demo_schools(db: Any) -> list[DemoSchool]:
    with owner_mode():
        return [
            build_demo_school(slug, name, seed=seed, password=DEMO_PASSWORD)
            for slug, name, seed in DEMO_SCHOOLS
        ]


def sign_in(demo: DemoSchool, email: str) -> ApiClient:
    client = ApiClient()
    response = client.post(
        "auth/login", {"school": demo.school.slug, "email": email, "password": DEMO_PASSWORD}
    )
    assert response.status_code == 200, response.content
    assert response.json()["school"]["slug"] == demo.school.slug
    return client


def ids(items: list[dict[str, Any]]) -> set[str]:
    return {str(item["id"]) for item in items}


@pytest.mark.parametrize("home_index", [0, 1])
def test_every_role_journey_stays_inside_its_school(
    demo_schools: list[DemoSchool], home_index: int
) -> None:
    home, other = demo_schools[home_index], demo_schools[1 - home_index]
    domain = f"@{home.school.slug}.test"
    home_students = {str(s.id) for s in home.students}
    foreign_student = other.students[0]
    with owner_mode(), school_context(other.school.id):
        foreign_assignment = Assignment.objects.filter(student=foreign_student).first()
    assert foreign_assignment is not None

    # ---------------------------------------------------------------- administrator
    admin = sign_in(home, home.admin.email)
    users = admin.get("users", limit=200).json()
    assert users["count"] == 1 + len(home.teachers) + len(home.students)
    assert all(u["email"].endswith(domain) for u in users["items"])
    assert ids(admin.get("students", limit=200).json()["items"]) == home_students
    assert admin.get(f"users/{foreign_student.id}").status_code == 404
    assert admin.get(f"assignments/{foreign_assignment.id}").status_code == 404
    assert admin.get("reports/dashboard").status_code == 200

    # ---------------------------------------------------------------- tutor (school-wide view)
    tutor_user = home.tutors[0]  # tutors the first group: students[0:6]
    tutees = {str(s.id) for s in home.students[:6]}
    tutor = sign_in(home, tutor_user.email)
    students = tutor.get("students", limit=200).json()["items"]
    assert ids(students) == home_students
    assert {str(s["id"]) for s in students if s["is_tutee"]} == tutees
    assert ids(tutor.get("students", limit=200, tutees_only="true").json()["items"]) == tutees
    assert tutor.get("students", search=foreign_student.email).json()["count"] == 0
    assert tutor.get(f"assignments/{foreign_assignment.id}").status_code == 404
    tutee, other_student = home.students[0], home.students[6]
    record = tutor.get(f"records/students/{tutee.id}")
    assert record.status_code == 200
    assert record.json()["summary"]["attended_sessions"] > 0  # demo history
    assert tutor.get(f"records/students/{other_student.id}").status_code == 403
    assert tutor.get(f"records/students/{foreign_student.id}").status_code == 404
    rooms = tutor.get("spaces").json()
    access = tutor.put(f"space-access/{tutee.id}", {"space_ids": [r["id"] for r in rooms]})
    assert access.status_code == 200
    assert tutor.put(f"space-access/{other_student.id}", {"space_ids": []}).status_code == 403

    # ---------------------------------------------------------------- student (own data only)
    student = sign_in(home, tutee.email)
    today = dt.date.fromisoformat(
        student.get("timetable/calendar", start="2000-01-03", end="2000-01-03").json()["today"]
    )
    next_week = today + dt.timedelta(days=7 - today.weekday())
    calendar = student.get(
        "timetable/calendar", start=str(next_week), end=str(next_week + dt.timedelta(days=3))
    ).json()
    bookable = [o for o in calendar["occurrences"] if o["can_book"]]
    assert bookable
    booked = student.post(
        "bookings", {"slot_id": bookable[0]["slot_id"], "date": bookable[0]["date"]}
    )
    assert booked.status_code == 201, booked.content
    own = student.get("assignments", limit=200).json()["items"]
    assert {str(a["student"]["id"]) for a in own} == {str(tutee.id)}
    assert student.get(f"records/students/{tutee.id}").status_code == 200
    assert student.get("students").status_code == 403
    assert student.get(f"assignments/{foreign_assignment.id}").status_code == 404
    assert student.delete(f"bookings/{booked.json()['id']}").status_code == 200

    # ---------------------------------------------------------------- teacher (own slots)
    two_weeks_ago = today - dt.timedelta(days=today.weekday() + 14)
    window = {"start": str(two_weeks_ago), "end": str(today)}
    for candidate in home.teachers:
        teacher = sign_in(home, candidate.email)
        occurrences = teacher.get("timetable/calendar", **window).json()["occurrences"]
        busy = [o for o in occurrences if o["can_open_roster"] and o["attended_count"]]
        if busy:
            break
    assert busy, "the demo data has attended sessions in some teacher's slots"
    roster = teacher.get(f"timetable/occurrences/{busy[0]['slot_id']}/{busy[0]['date']}").json()
    entry = next(e for e in roster["entries"] if e["attended"] and e["can_mark"])
    path = f"bookings/{entry['booking_id']}/attendance"
    assert teacher.put(path, {"present": False}).json()["attended"] is False
    assert teacher.put(path, {"present": True}).json()["attended"] is True
    assert {
        str(a["student"]["id"]) for a in teacher.get("assignments", limit=200).json()["items"]
    } <= home_students
    assert teacher.get(f"assignments/{foreign_assignment.id}").status_code == 404

    # Signing in with another school's slug never works, even with a valid password.
    wrong = ApiClient().post(
        "auth/login",
        {"school": other.school.slug, "email": tutee.email, "password": DEMO_PASSWORD},
    )
    assert wrong.status_code == 401
