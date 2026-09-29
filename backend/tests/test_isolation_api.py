"""Application-level isolation: a school A administrator probing school B objects.

The administrator has the widest permissions (scope ``all``), so any cross-school leak
would show up here first. Every lookup of a school B id must answer 404 and every list
must contain only school A ids.
"""

from __future__ import annotations

import json

import pytest

from tests.conftest import ApiClient, SchoolWorld, last_monday, next_monday

pytestmark = pytest.mark.django_db


def _read_probes(b: SchoolWorld) -> list[str]:
    return [
        f"users/{b.student.id}",
        f"groups/{b.group.id}",
        f"academic-years/{b.year.id}/terms",
        f"activities/{b.activity.id}",
        f"assignments/{b.assignment.id}",
        f"timetable/occurrences/{b.weekly_slot.id}/{last_monday().isoformat()}",
        f"records/students/{b.student.id}",
        f"records/students/{b.student.id}/export?format=pdf",
        f"space-access/{b.student.id}",
    ]


def _write_probes(b: SchoolWorld) -> list[tuple[str, str, dict]]:
    monday = last_monday().isoformat()
    return [
        ("patch", f"users/{b.student.id}", {"full_name": "Hacked Name"}),
        ("post", f"users/{b.student.id}/deactivate", {}),
        ("put", f"users/{b.teacher.id}/roles", {"role_ids": [str(b.roles["SCHOOL_ADMIN"].id)]}),
        ("put", f"users/{b.teacher.id}/spaces", {"space_ids": []}),
        ("post", f"users/{b.admin.id}/send-password-reset", {}),
        ("patch", f"groups/{b.group.id}", {"name": "Hacked"}),
        ("delete", f"groups/{b.group.id}", {}),
        ("delete", f"groups/{b.group.id}/students/{b.student.id}", {}),
        ("patch", f"academic-years/{b.year.id}", {"name": "Hacked"}),
        ("patch", f"terms/{b.term.id}", {"name": "Hacked"}),
        ("patch", f"spaces/{b.space.id}", {"name": "Hacked"}),
        ("delete", f"spaces/{b.space.id}", {}),
        ("patch", f"activities/{b.activity.id}", {"title": "Hacked"}),
        ("post", f"activities/{b.draft.id}/status", {"status": "PROPOSED"}),
        ("post", f"activities/{b.activity.id}/status", {"status": "COMPLETED"}),
        ("post", f"assignments/{b.assignment.id}/complete", {}),
        ("patch", f"assignments/{b.assignment.id}/notes", {"notes": "x"}),
        ("delete", f"bookings/{b.booking.id}", {}),
        ("patch", f"bookings/{b.booking.id}", {"assignment_id": None}),
        ("put", f"bookings/{b.booking.id}/attendance", {"present": True}),
        ("patch", f"timetable/slots/{b.weekly_slot.id}", {"is_active": False}),
        ("delete", f"timetable/slots/{b.weekly_slot.id}", {}),
        (
            "put",
            "timetable/overrides",
            {"slot_id": str(b.weekly_slot.id), "date": monday, "is_cancelled": True},
        ),
        ("put", f"space-access/{b.student.id}", {"space_ids": []}),
        ("patch", f"students/{b.student.id}", {"idalu": "1"}),
        (
            "post",
            f"academic-years/{b.year.id}/promote",
            {"name": "X", "start_date": "2040-09-01", "end_date": "2041-06-30"},
        ),
        ("post", f"notifications/{b.notification.id}/read", {}),
        ("patch", f"school/time-slots/{b.slot.id}", {"name": "Hacked"}),
        ("patch", f"school/ambits/{b.ambit.id}", {"name": "Hacked"}),
        ("patch", f"roles/{b.roles['TEACHER'].id}", {"name": "Hacked"}),
    ]


def test_admin_cannot_read_other_school_objects(world_a: SchoolWorld, world_b: SchoolWorld) -> None:
    api = ApiClient(world_a.admin)
    for path in _read_probes(world_b):
        response = api.client.get(f"/api/v1/{path}")
        assert response.status_code == 404, f"GET {path} -> {response.status_code}"


def test_admin_cannot_modify_other_school_objects(
    world_a: SchoolWorld, world_b: SchoolWorld
) -> None:
    api = ApiClient(world_a.admin)
    for method, path, body in _write_probes(world_b):
        response = getattr(api, method)(path, body) if method != "delete" else api.delete(path)
        assert response.status_code in (403, 404), (
            f"{method.upper()} {path} -> {response.status_code}"
        )
    # Nothing in school B changed.
    b_admin = ApiClient(world_b.admin)
    assert b_admin.get(f"users/{world_b.student.id}").json()["full_name"] == "Alumne Prova"
    assert b_admin.get(f"activities/{world_b.activity.id}").json()["title"] == "Robòtica"


def test_cross_school_references_in_payloads_are_rejected(
    world_a: SchoolWorld, world_b: SchoolWorld
) -> None:
    api = ApiClient(world_a.admin)
    attempts = [
        (
            "post",
            "assignments",
            {"student_id": str(world_b.student.id), "activity_id": str(world_a.activity.id)},
        ),
        (
            "post",
            "assignments",
            {"student_id": str(world_a.other_student.id), "activity_id": str(world_b.activity.id)},
        ),
        ("post", f"groups/{world_a.group.id}/students", {"student_ids": [str(world_b.student.id)]}),
        ("put", f"users/{world_a.teacher.id}/spaces", {"space_ids": [str(world_b.space.id)]}),
        (
            "put",
            f"users/{world_a.teacher.id}/roles",
            {"role_ids": [str(world_b.roles["SCHOOL_ADMIN"].id)]},
        ),
        (
            "post",
            "activities",
            {
                "title": "X activity",
                "ambit_id": str(world_b.ambit.id),
                "academic_year_id": str(world_a.year.id),
            },
        ),
        ("post", "groups", {"name": "Z", "academic_year_id": str(world_b.year.id)}),
        (
            "post",
            "bookings",
            {"slot_id": str(world_b.weekly_slot.id), "date": str(next_monday())},
        ),
        (
            "post",
            "bookings",
            {
                "slot_id": str(world_a.weekly_slot.id),
                "date": str(next_monday()),
                "student_id": str(world_b.student.id),
            },
        ),
        (
            "post",
            "bookings",
            {
                "slot_id": str(world_a.weekly_slot.id),
                "date": str(next_monday()),
                "student_id": str(world_a.other_student.id),
                "assignment_id": str(world_b.assignment.id),
            },
        ),
        (
            "post",
            "timetable/slots",
            {
                "academic_year_id": str(world_a.year.id),
                "weekday": 2,
                "time_slot_id": str(world_a.slot.id),
                "space_id": str(world_b.space.id),
                "teacher_id": str(world_a.teacher.id),
            },
        ),
        (
            "post",
            "timetable/closures",
            {
                "space_id": str(world_b.space.id),
                "date": str(next_monday()),
                "time_slot_id": str(world_a.slot.id),
            },
        ),
        ("put", f"space-access/{world_a.student.id}", {"space_ids": [str(world_b.space.id)]}),
        (
            "post",
            "users",
            {
                "email": "new@escola-a.test",
                "full_name": "New Person",
                "role_ids": [str(world_b.roles["STUDENT"].id)],
            },
        ),
    ]
    for method, path, body in attempts:
        response = getattr(api, method)(path, body)
        assert response.status_code in (404, 422), (
            f"{method.upper()} {path} accepted foreign reference: {response.status_code}"
        )


def test_lists_only_contain_own_school_data(world_a: SchoolWorld, world_b: SchoolWorld) -> None:
    api = ApiClient(world_a.admin)
    foreign_ids = {
        str(x)
        for x in (
            world_b.student.id,
            world_b.admin.id,
            world_b.teacher.id,
            world_b.group.id,
            world_b.activity.id,
            world_b.assignment.id,
            world_b.space.id,
            world_b.year.id,
            world_b.slot.id,
            world_b.ambit.id,
            world_b.school.id,
        )
    }
    monday = last_monday().isoformat()
    for path in [
        "users",
        "groups",
        "students",
        "academic-years",
        "activities",
        "assignments",
        "spaces",
        "roles",
        "school",
        "school/time-slots",
        "school/ambits",
        "notifications",
        "audit-events",
        f"timetable/calendar?start={monday}&end={monday}",
        f"timetable/slots?academic_year_id={world_a.year.id}",
        f"timetable/closures?start={monday}&end={monday}",
        f"timetable/overrides?start={monday}&end={monday}",
        f"records/students/{world_a.student.id}",
        "reports/dashboard",
        "reports/students-without-active-assignment",
    ]:
        response = api.client.get(f"/api/v1/{path}")
        assert response.status_code == 200, f"GET {path} -> {response.status_code}"
        text = json.dumps(response.json())
        leaked = [i for i in foreign_ids if i in text]
        assert not leaked, f"GET {path} leaks ids of another school: {leaked}"
    csv_text = api.client.get("/api/v1/reports/assignments.csv").content.decode()
    assert world_b.student.email not in csv_text
    assert world_a.student.email in csv_text
    records_csv = api.client.get("/api/v1/records/export.csv").content.decode("utf-8-sig")
    # One "Proposta" row per assignment of school A only (school B has the same names).
    proposal_rows = [line for line in records_csv.splitlines() if line.startswith('"Proposta"')]
    assert len(proposal_rows) == 2


def test_same_email_can_exist_in_two_schools(world_a: SchoolWorld, world_b: SchoolWorld) -> None:
    api = ApiClient(world_a.admin)
    response = api.post(
        "users",
        {
            "email": world_b.student.email,
            "full_name": "Homonym",
            "role_ids": [str(world_a.roles["STUDENT"].id)],
        },
    )
    assert response.status_code == 201
