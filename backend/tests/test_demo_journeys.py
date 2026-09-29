"""End-to-end journeys on the two synthetic demo schools (what `seed_demo` creates).

Every role signs in with the real login endpoint and walks its main workflow; each step
also checks that nothing from the other demo school is visible.
"""

from __future__ import annotations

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
    taken = {
        str(a["activity"]["id"])
        for a in tutor.get("assignments", student_id=str(tutee.id), limit=200).json()["items"]
    }
    free = next(a for a in tutor.get("activities").json() if str(a["id"]) not in taken)
    created = tutor.post("assignments", {"student_id": str(tutee.id), "activity_id": free["id"]})
    assert created.status_code == 201, created.content
    assert tutor.post(f"assignments/{created.json()['id']}/start").status_code == 200
    denied = tutor.post(
        "assignments", {"student_id": str(other_student.id), "activity_id": free["id"]}
    )
    assert denied.status_code == 403
    visible_other = tutor.get("assignments", student_id=str(other_student.id)).json()["items"]
    assert visible_other  # school-wide visibility...
    pending = [a for a in visible_other if a["status"] == "ASSIGNED"]
    if pending:  # ...but actions stay limited to the tutor's own group
        assert tutor.post(f"assignments/{pending[0]['id']}/start").status_code == 403

    # ---------------------------------------------------------------- teacher (taught only)
    teacher = sign_in(home, home.teachers[-1].email)
    assert teacher.get("schedule/board").status_code == 200
    taught = teacher.get("assignments", limit=200).json()["items"]
    assert {str(a["student"]["id"]) for a in taught} <= home_students
    blocked = teacher.post("assignments", {"student_id": str(tutee.id), "activity_id": free["id"]})
    assert blocked.status_code == 403
    assert teacher.get(f"assignments/{foreign_assignment.id}").status_code == 404

    # ---------------------------------------------------------------- student (own data only)
    student = sign_in(home, tutee.email)
    own = student.get("assignments", limit=200).json()["items"]
    assert own
    assert {str(a["student"]["id"]) for a in own} == {str(tutee.id)}
    assert free["id"] in {str(a["activity"]["id"]) for a in own}  # the tutor's new proposal
    assert student.get("schedule/me").status_code == 200
    assert student.get("students").status_code == 403
    assert student.get(f"assignments/{foreign_assignment.id}").status_code == 404

    # Signing in with another school's slug never works, even with a valid password.
    wrong = ApiClient().post(
        "auth/login",
        {"school": other.school.slug, "email": tutee.email, "password": DEMO_PASSWORD},
    )
    assert wrong.status_code == 401
