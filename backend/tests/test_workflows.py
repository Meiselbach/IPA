"""IPA business rules (docs/migration/feature-inventory.md §5) through the API."""

from __future__ import annotations

import csv
import datetime as dt
import io

import pytest
from django.utils import timezone

from ipa.assignments.models import Attendance
from ipa.audit.models import AuditEvent
from ipa.core.owner import owner_mode
from ipa.notifications.models import Notification
from tests.conftest import ApiClient, SchoolWorld, last_monday

pytestmark = pytest.mark.django_db


def place(api: ApiClient, world: SchoolWorld, assignment_id: str, weekday: int) -> object:
    return api.post(
        "enrollments",
        {"assignment_id": assignment_id, "weekday": weekday, "time_slot_id": str(world.slot.id)},
    )


def test_publishing_generates_weekday_sessions(world_a: SchoolWorld) -> None:
    api = ApiClient(world_a.teacher)
    created = api.post(
        "activities",
        {
            "title": "Hort escolar",
            "ambit_id": str(world_a.ambit.id),
            "academic_year_id": str(world_a.year.id),
        },
    )
    assert created.status_code == 201
    activity_id = created.json()["id"]
    no_space = api.post(f"activities/{activity_id}/publish")
    assert no_space.json()["error"]["code"] == "activity.space_required"
    api.patch(f"activities/{activity_id}", {"space_id": str(world_a.space.id)})
    published = api.post(f"activities/{activity_id}/publish")
    assert published.json()["status"] == "PUBLISHED"
    sessions = api.get(f"activities/{activity_id}/sessions").json()
    assert sorted(s["weekday"] for s in sessions) == [0, 1, 2, 3, 4]
    assert api.post(f"activities/{activity_id}/publish").status_code == 422


def test_only_published_activities_can_be_assigned(world_a: SchoolWorld) -> None:
    response = ApiClient(world_a.admin).post(
        "assignments", {"student_id": str(world_a.student.id), "activity_id": str(world_a.draft.id)}
    )
    assert response.json()["error"]["code"] == "assignment.activity_not_published"


def test_assignment_is_unique_per_student_and_activity(world_a: SchoolWorld) -> None:
    response = ApiClient(world_a.admin).post(
        "assignments",
        {"student_id": str(world_a.student.id), "activity_id": str(world_a.activity.id)},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "assignment.duplicate"


def test_only_students_receive_assignments(world_a: SchoolWorld) -> None:
    response = ApiClient(world_a.admin).post(
        "assignments",
        {"student_id": str(world_a.teacher.id), "activity_id": str(world_a.activity.id)},
    )
    assert response.status_code == 404


def test_assignment_creates_student_notification(world_a: SchoolWorld) -> None:
    response = ApiClient(world_a.admin).post(
        "assignments",
        {"student_id": str(world_a.other_student.id), "activity_id": str(world_a.activity.id)},
    )
    assert response.status_code == 201
    notes = ApiClient(world_a.other_student).get("notifications").json()["items"]
    assert notes[0]["type"] == "ASSIGNMENT_CREATED"
    assert notes[0]["params"]["activity_title"] == "Robòtica"


def test_student_placement_rules(world_a: SchoolWorld) -> None:
    student = ApiClient(world_a.student)
    admin = ApiClient(world_a.admin)
    second = admin.post(
        "assignments",
        {"student_id": str(world_a.student.id), "activity_id": str(world_a.other_activity.id)},
    ).json()
    # Monday is already taken by the first assignment (fixture).
    taken = place(student, world_a, second["id"], 0)
    assert taken.status_code == 409
    assert taken.json()["error"]["code"] == "enrollment.slot_taken"
    assert taken.json()["error"]["params"]["activity_title"] == "Robòtica"
    ok = place(student, world_a, second["id"], 1)
    assert ok.status_code == 201
    again = place(student, world_a, second["id"], 1)
    assert again.status_code == 409
    # The same assignment may be placed on several days (reference behaviour).
    assert place(student, world_a, str(world_a.assignment.id), 3).status_code == 201
    weekend = place(student, world_a, second["id"], 6)
    assert weekend.json()["error"]["code"] == "enrollment.weekday_not_allowed"
    schedule = student.get("schedule/me").json()
    assert {p["weekday"] for p in schedule["placements"]} == {0, 1, 3}


def test_removed_placement_frees_the_slot(world_a: SchoolWorld) -> None:
    student = ApiClient(world_a.student)
    assert student.delete(f"enrollments/{world_a.enrollment.id}").status_code == 200
    assert place(student, world_a, str(world_a.assignment.id), 0).status_code == 201


def test_teacher_attendance_starts_and_unstarts_assignment(world_a: SchoolWorld) -> None:
    teacher = ApiClient(world_a.teacher)
    monday = last_monday()
    path = f"enrollments/{world_a.enrollment.id}/attendance/{monday.isoformat()}"
    assert teacher.put(path, {"present": True}).status_code == 200
    detail = teacher.get(f"assignments/{world_a.assignment.id}").json()
    assert detail["status"] == "IN_PROGRESS"
    assert detail["class_count"] == 1
    assert teacher.put(path, {"present": False}).status_code == 200
    detail = teacher.get(f"assignments/{world_a.assignment.id}").json()
    assert detail["status"] == "ASSIGNED"
    assert detail["class_count"] == 0


def test_manual_start_is_not_undone_by_attendance_removal(world_a: SchoolWorld) -> None:
    ApiClient(world_a.tutor).post(f"assignments/{world_a.assignment.id}/start")
    teacher = ApiClient(world_a.teacher)
    path = f"enrollments/{world_a.enrollment.id}/attendance/{last_monday().isoformat()}"
    teacher.put(path, {"present": True})
    teacher.put(path, {"present": False})
    assert teacher.get(f"assignments/{world_a.assignment.id}").json()["status"] == "IN_PROGRESS"


def test_attendance_date_rules(world_a: SchoolWorld) -> None:
    teacher = ApiClient(world_a.teacher)
    tuesday = last_monday() + dt.timedelta(days=1)
    wrong_day = teacher.put(
        f"enrollments/{world_a.enrollment.id}/attendance/{tuesday}", {"present": True}
    )
    assert wrong_day.json()["error"]["code"] == "attendance.wrong_weekday"
    future_monday = timezone.localdate() + dt.timedelta(days=7 - timezone.localdate().weekday())
    future = teacher.put(
        f"enrollments/{world_a.enrollment.id}/attendance/{future_monday}", {"present": True}
    )
    assert future.json()["error"]["code"] == "attendance.date_out_of_range"


def test_tutor_presence_check_does_not_count_as_class(world_a: SchoolWorld) -> None:
    tutor = ApiClient(world_a.tutor)
    path = f"enrollments/{world_a.enrollment.id}/presence/{last_monday().isoformat()}"
    assert tutor.put(path, {"present": True}).status_code == 200
    detail = tutor.get(f"assignments/{world_a.assignment.id}").json()
    assert detail["class_count"] == 0
    assert detail["status"] == "ASSIGNED"
    with owner_mode():
        assert Attendance.unscoped.filter(kind=Attendance.Kind.PRESENCE).count() == 1


def test_closing_frees_slots_and_blocks_changes(world_a: SchoolWorld) -> None:
    teacher = ApiClient(world_a.teacher)
    teacher.put(
        f"enrollments/{world_a.enrollment.id}/attendance/{last_monday()}", {"present": True}
    )
    closed = teacher.post(f"assignments/{world_a.assignment.id}/incomplete").json()
    assert closed["status"] == "INCOMPLETE"
    assert closed["placements"] == []
    assert closed["planned_count"] == 1
    assert closed["class_count"] == 1  # history survives
    assert teacher.post(f"assignments/{world_a.assignment.id}/complete").status_code == 422
    student = ApiClient(world_a.student)
    assert place(student, world_a, str(world_a.assignment.id), 2).json()["error"]["code"] == (
        "enrollment.assignment_closed"
    )
    second = (
        ApiClient(world_a.admin)
        .post(
            "assignments",
            {"student_id": str(world_a.student.id), "activity_id": str(world_a.other_activity.id)},
        )
        .json()
    )
    assert place(student, world_a, second["id"], 0).status_code == 201  # Monday is free again
    types = [n["type"] for n in student.get("notifications").json()["items"]]
    assert "ASSIGNMENT_INCOMPLETE" in types


def test_capacity_enforced_only_when_enabled(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    assert admin.patch("school", {"enforce_capacity": True}).json()["enforce_capacity"] is True
    # Space capacity is 2 and Monday already holds one student.
    second = admin.post(
        "assignments",
        {"student_id": str(world_a.other_student.id), "activity_id": str(world_a.activity.id)},
    ).json()
    assert place(ApiClient(world_a.other_student), world_a, second["id"], 0).status_code == 201
    third = admin.post(
        "assignments",
        {"student_id": str(world_a.outsider_student.id), "activity_id": str(world_a.activity.id)},
    ).json()
    full = place(ApiClient(world_a.outsider_student), world_a, third["id"], 0)
    assert full.status_code == 409
    assert full.json()["error"]["code"] == "enrollment.session_full"


def test_cancelled_session_rejects_placements(world_a: SchoolWorld) -> None:
    teacher = ApiClient(world_a.teacher)
    sessions = teacher.get(f"activities/{world_a.activity.id}/sessions").json()
    wednesday = next(s for s in sessions if s["weekday"] == 2)
    assert teacher.patch(f"sessions/{wednesday['id']}", {"status": "CANCELLED"}).status_code == 200
    response = place(ApiClient(world_a.student), world_a, str(world_a.assignment.id), 2)
    assert response.json()["error"]["code"] == "enrollment.session_cancelled"


def test_archived_activity_keeps_history_and_blocks_edits(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    assert admin.post(f"activities/{world_a.activity.id}/archive").status_code == 200
    assert admin.patch(f"activities/{world_a.activity.id}", {"title": "X"}).status_code == 422
    assert admin.delete(f"activities/{world_a.activity.id}").status_code == 409
    assert ApiClient(world_a.student).get("assignments").json()["count"] == 1


def test_history_filters_by_term_and_year(world_a: SchoolWorld) -> None:
    api = ApiClient(world_a.admin)
    assert api.get("assignments", term_id=str(world_a.term.id)).json()["count"] == 2
    assert api.get("assignments", academic_year_id=str(world_a.year.id)).json()["count"] == 2
    assert api.get("assignments", status="COMPLETED").json()["count"] == 0


def test_staff_viewing_student_history_is_audited(world_a: SchoolWorld) -> None:
    ApiClient(world_a.tutor).get("assignments", student_id=str(world_a.student.id))
    with owner_mode():
        assert AuditEvent.objects.filter(
            action="student.history_viewed", target_id=str(world_a.student.id)
        ).exists()


def test_csv_export_neutralises_formulas_and_is_audited(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    admin.patch(f"users/{world_a.student.id}", {"full_name": '=HYPERLINK("http://x","a")'})
    response = admin.client.get("/api/v1/reports/assignments.csv")
    assert response.status_code == 200
    assert response["Content-Disposition"].startswith("attachment;")
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert rows[0][0] == "Alumne"
    names = [row[0] for row in rows[1:]]
    assert all(not name.startswith("=") for name in names)
    assert any(name.startswith("'=HYPERLINK") for name in names)
    with owner_mode():
        assert AuditEvent.objects.filter(action="report.assignments_exported").exists()


def test_students_without_active_assignment(world_a: SchoolWorld) -> None:
    listed = ApiClient(world_a.admin).get("reports/students-without-active-assignment").json()
    assert {s["id"] for s in listed} == {str(world_a.other_student.id)}


def test_dashboard_counts(world_a: SchoolWorld) -> None:
    data = ApiClient(world_a.admin).get("reports/dashboard").json()
    assert data["students"] == 3
    assert data["assignments"] == 2
    assert {row["status"]: row["count"] for row in data["activities_by_status"]} == {
        "DRAFT": 1,
        "PUBLISHED": 2,
    }


def test_notifications_read_flow(world_a: SchoolWorld) -> None:
    api = ApiClient(world_a.student)
    assert api.get("notifications/unread-count").json() == {"unread": 1}
    assert api.post(f"notifications/{world_a.notification.id}/read").status_code == 200
    assert api.get("notifications/unread-count").json() == {"unread": 0}
    with owner_mode():
        assert Notification.unscoped.filter(read_at__isnull=False).count() == 1


def test_school_settings_and_time_slots(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    patched = admin.patch("school", {"teaching_weekdays": [0, 2, 4], "timezone": "Europe/Madrid"})
    assert patched.json()["teaching_weekdays"] == [0, 2, 4]
    assert admin.patch("school", {"timezone": "Mars/Base"}).status_code == 422
    slot = admin.post(
        "school/time-slots", {"name": "Tarda", "start_time": "15:00", "end_time": "16:00"}
    )
    assert slot.status_code == 201
    bad = admin.post("school/time-slots", {"name": "X", "start_time": "16:00", "end_time": "15:00"})
    assert bad.status_code == 422
    assert admin.delete(f"school/time-slots/{world_a.slot.id}").status_code == 409  # in use
    assert ApiClient(world_a.student).patch("school", {"name": "Hacked"}).status_code == 403


def test_academic_structure_management(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    year = admin.post(
        "academic-years",
        {"name": "Proper curs", "start_date": "2030-09-01", "end_date": "2031-06-30"},
    ).json()
    term = admin.post(
        f"academic-years/{year['id']}/terms",
        {"name": "T1", "ordinal": 1, "start_date": "2030-09-01", "end_date": "2030-12-20"},
    )
    assert term.status_code == 201
    overlap = admin.post(
        f"academic-years/{year['id']}/terms",
        {"name": "T2", "ordinal": 2, "start_date": "2030-12-01", "end_date": "2031-03-01"},
    )
    assert overlap.json()["error"]["code"] == "term.overlaps"
    group = admin.post(
        "groups",
        {"name": "3r A", "academic_year_id": year["id"], "tutor_id": str(world_a.tutor.id)},
    ).json()
    assert (
        admin.post(
            f"groups/{group['id']}/students", {"student_ids": [str(world_a.teacher.id)]}
        ).status_code
        == 422
    )
    assert (
        admin.post(
            f"groups/{group['id']}/students", {"student_ids": [str(world_a.student.id)]}
        ).status_code
        == 200
    )
    detail = admin.get(f"groups/{group['id']}").json()
    assert [s["id"] for s in detail["students"]] == [str(world_a.student.id)]
    made_current = admin.post(f"academic-years/{year['id']}/make-current").json()
    assert made_current["is_current"] is True
    years = admin.get("academic-years").json()
    assert sum(1 for y in years if y["is_current"]) == 1


def test_csv_user_import(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    csv_text = (
        "correu;nom;rol;grup\n"
        "nova.alumna@escola-a.test;Nova Alumna;STUDENT;1r A\n"
        "nou.docent@escola-a.test;Nou Docent;TEACHER;\n"
    )
    preview = admin.post("users/import", {"csv": csv_text, "dry_run": True}).json()
    assert preview["dry_run"] is True
    assert [row["status"] for row in preview["rows"]] == ["ok", "ok"]
    bad = admin.post(
        "users/import", {"csv": csv_text + "not-an-email;X;STUDENT;\n", "dry_run": False}
    ).json()
    assert bad["created"] == 0  # all-or-nothing
    assert bad["rows"][2]["errors"] == ["email.invalid", "full_name.invalid"]
    done = admin.post(
        "users/import", {"csv": csv_text, "dry_run": False, "send_invitations": False}
    ).json()
    assert done["created"] == 2
    users = admin.get("users", search="Nova Alumna").json()["items"]
    assert users[0]["status"] == "INVITED"
    assert users[0]["groups"][0]["name"] == "1r A"


def test_validation_errors_never_echo_input(world_a: SchoolWorld) -> None:
    response = ApiClient(world_a.admin).post(
        "users", {"email": "not-an-email-secret-value", "full_name": "X", "role_ids": []}
    )
    assert response.status_code == 422
    assert "secret-value" not in response.content.decode()


def test_space_management_and_teacher_assignment(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    created = admin.post(
        "spaces",
        {"name": "Hort", "capacity": 12, "kind": "Exterior", "ambit_id": str(world_a.ambit.id)},
    )
    assert created.status_code == 201
    space_id = created.json()["id"]
    assert admin.post("spaces", {"name": "Hort", "capacity": 5}).status_code == 409
    patched = admin.patch(f"spaces/{space_id}", {"capacity": 15, "clear_ambit": True})
    assert patched.json()["capacity"] == 15
    assert patched.json()["ambit"] is None
    assert (
        admin.put(f"users/{world_a.other_teacher.id}/spaces", {"space_ids": [space_id]}).status_code
        == 200
    )
    mine = ApiClient(world_a.other_teacher).get("spaces").json()
    assert [s["name"] for s in mine if s["assigned_to_me"]] == ["Hort"]
    assert admin.delete(f"spaces/{world_a.space.id}").status_code == 409  # in use
    assert admin.delete(f"spaces/{space_id}").status_code == 200
