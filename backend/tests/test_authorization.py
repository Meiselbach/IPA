"""Authorization within one school: role permissions and object-level scopes.

Mirrors docs/security/authorization-matrix.md. The reference application exposed every
student's data to every logged-in user; these tests pin the corrected behaviour.
"""

from __future__ import annotations

import pytest

from tests.conftest import ApiClient, SchoolWorld, last_monday, next_monday

pytestmark = pytest.mark.django_db


def ids(items: list[dict]) -> set[str]:
    return {item["id"] for item in items}


# ------------------------------------------------------------------ students


def test_student_sees_only_own_assignments(world_a: SchoolWorld) -> None:
    api = ApiClient(world_a.student)
    listed = api.get("assignments").json()["items"]
    assert ids(listed) == {str(world_a.assignment.id)}
    assert listed[0]["notes"] is None  # staff notes are never shown to students
    assert api.get(f"assignments/{world_a.other_assignment.id}").status_code == 404
    assert api.get("assignments", student_id=str(world_a.outsider_student.id)).json()["count"] == 0


def test_student_cannot_use_staff_endpoints(world_a: SchoolWorld) -> None:
    api = ApiClient(world_a.student)
    for path in [
        "users",
        "students",
        "groups",
        f"groups/{world_a.group.id}",
        "reports/dashboard",
        "audit-events",
        "reports/assignments.csv",
        "records/export.csv",
        f"timetable/occurrences/{world_a.weekly_slot.id}/{last_monday()}",
    ]:
        assert api.client.get(f"/api/v1/{path}").status_code == 403, path
    assert (
        api.post(
            "assignments",
            {"student_id": str(world_a.student.id), "activity_id": str(world_a.other_activity.id)},
        ).status_code
        == 403
    )
    assert api.post(f"assignments/{world_a.assignment.id}/complete").status_code == 403
    attendance = api.put(f"bookings/{world_a.booking.id}/attendance", {"present": True})
    assert attendance.status_code == 403


def test_student_space_list_hides_teachers(world_a: SchoolWorld) -> None:
    spaces = ApiClient(world_a.student).get("spaces").json()
    assert spaces
    assert all(space["teachers"] is None for space in spaces)


def test_student_only_sees_published_activities(world_a: SchoolWorld) -> None:
    listed = ApiClient(world_a.student).get("activities").json()
    assert str(world_a.draft.id) not in ids(listed)
    assert ApiClient(world_a.student).get(f"activities/{world_a.draft.id}").status_code == 404


def test_student_cannot_touch_someone_elses_bookings(world_a: SchoolWorld) -> None:
    outsider = ApiClient(world_a.outsider_student)
    for_someone_else = outsider.post(
        "bookings",
        {
            "slot_id": str(world_a.weekly_slot.id),
            "date": str(next_monday()),
            "student_id": str(world_a.student.id),
        },
    )
    assert for_someone_else.status_code == 404
    assert outsider.delete(f"bookings/{world_a.booking.id}").status_code == 404
    assert (
        outsider.patch(f"bookings/{world_a.booking.id}", {"assignment_id": None}).status_code == 404
    )


def test_teacher_sees_only_taught_assignments(world_a: SchoolWorld) -> None:
    api = ApiClient(world_a.teacher)
    listed = api.get("assignments").json()["items"]
    assert ids(listed) == {str(world_a.assignment.id)}
    assert listed[0]["notes"] == "Observació interna"
    assert api.get(f"assignments/{world_a.other_assignment.id}").status_code == 404
    students = api.get("students").json()["items"]
    assert ids(students) == {str(world_a.student.id)}


def test_teacher_can_close_only_taught_assignments(world_a: SchoolWorld) -> None:
    other = ApiClient(world_a.other_teacher)
    assert other.post(f"assignments/{world_a.assignment.id}/complete").status_code == 404
    teacher = ApiClient(world_a.teacher)
    response = teacher.post(f"assignments/{world_a.assignment.id}/complete")
    assert response.status_code == 200
    assert response.json()["status"] == "COMPLETED"


def test_teacher_attendance_only_in_own_slots(world_a: SchoolWorld) -> None:
    path = f"bookings/{world_a.booking.id}/attendance"
    assert ApiClient(world_a.other_teacher).put(path, {"present": True}).status_code == 404
    assert ApiClient(world_a.teacher).put(path, {"present": True}).status_code == 200


def test_teacher_manages_only_own_activities(world_a: SchoolWorld) -> None:
    other = ApiClient(world_a.other_teacher)
    assert other.patch(f"activities/{world_a.activity.id}", {"title": "Nope"}).status_code == 404
    proposed = other.post(f"activities/{world_a.draft.id}/status", {"status": "PROPOSED"})
    assert proposed.status_code == 404
    mine = ApiClient(world_a.teacher).patch(
        f"activities/{world_a.draft.id}", {"title": "Nou títol"}
    )
    assert mine.status_code == 200


def test_teacher_calendar_limited_to_own_slots(world_a: SchoolWorld) -> None:
    monday = str(last_monday())
    calendar = ApiClient(world_a.other_teacher).get("timetable/calendar", start=monday, end=monday)
    slot_ids = {o["slot_id"] for o in calendar.json()["occurrences"]}
    assert slot_ids == {str(world_a.other_weekly_slot.id)}
    roster = ApiClient(world_a.other_teacher).get(
        f"timetable/occurrences/{world_a.weekly_slot.id}/{monday}"
    )
    assert roster.status_code == 404


def _book_outsider(world: SchoolWorld) -> str:
    """Book the non-tutee student into the other room last Monday; returns the booking id."""
    from ipa.core.owner import owner_mode
    from ipa.core.tenancy import school_context
    from ipa.scheduling.models import Booking

    with owner_mode(), school_context(world.school.id):
        booking = Booking.objects.create(
            student=world.outsider_student,
            slot=world.other_weekly_slot,
            time_slot=world.slot,
            date=last_monday(),
            assignment=world.other_assignment,
            booked_by=world.outsider_student,
        )
    return str(booking.id)


def test_tutor_sees_all_groups_and_students_of_own_school(world_a: SchoolWorld) -> None:
    """School request: tutors see every student of their own school (not only their group)."""
    api = ApiClient(world_a.tutor)
    assert ids(api.get("groups").json()) == {str(world_a.group.id), str(world_a.other_group.id)}
    assert api.get(f"groups/{world_a.other_group.id}").status_code == 200
    students = {s["id"]: s for s in api.get("students").json()["items"]}
    assert set(students) == {
        str(world_a.student.id),
        str(world_a.other_student.id),
        str(world_a.outsider_student.id),
    }
    assert students[str(world_a.student.id)]["is_tutee"] is True
    assert students[str(world_a.outsider_student.id)]["is_tutee"] is False
    tutees = ids(api.get("students", tutees_only="true").json()["items"])
    assert tutees == {str(world_a.student.id), str(world_a.other_student.id)}
    # Histories of every student of the school, including teacher notes (staff view).
    outsider = api.get(f"assignments/{world_a.other_assignment.id}")
    assert outsider.status_code == 200
    assert api.get("assignments").json()["count"] == 2


def test_tutor_never_sees_other_school(world_a: SchoolWorld, world_b: SchoolWorld) -> None:
    api = ApiClient(world_a.tutor)
    student_ids = ids(api.get("students").json()["items"])
    assert str(world_b.student.id) not in student_ids
    assert api.get(f"groups/{world_b.group.id}").status_code == 404
    assert api.get(f"assignments/{world_b.assignment.id}").status_code == 404
    assert api.get("assignments", student_id=str(world_b.student.id)).json()["count"] == 0
    monday = str(last_monday())
    roster = api.get(f"timetable/occurrences/{world_b.weekly_slot.id}/{monday}")
    assert roster.status_code == 404
    calendar = api.get("timetable/calendar", start=monday, end=monday).json()
    assert str(world_b.weekly_slot.id) not in {o["slot_id"] for o in calendar["occurrences"]}
    assert api.get(f"records/students/{world_b.student.id}").status_code == 404
    assert api.put(f"space-access/{world_b.student.id}", {"space_ids": []}).status_code == 404


def test_tutor_acts_only_on_own_group(world_a: SchoolWorld) -> None:
    api = ApiClient(world_a.tutor)
    # Tutors no longer create proposals for students (reference `codex/upload-clean`).
    assigned = api.post(
        "assignments",
        {"student_id": str(world_a.other_student.id), "activity_id": str(world_a.activity.id)},
    )
    assert assigned.status_code == 403
    booking = {"slot_id": str(world_a.weekly_slot.id), "date": str(next_monday())}
    own = api.post("bookings", {**booking, "student_id": str(world_a.other_student.id)})
    assert own.status_code == 201  # booking on behalf of an own-group student
    other = api.post("bookings", {**booking, "student_id": str(world_a.outsider_student.id)})
    assert other.status_code == 403  # visible school-wide, but not the tutor's own group
    assert other.json()["error"]["code"] == "student.out_of_scope"


def test_tutor_calendar_and_rosters_cover_whole_school(world_a: SchoolWorld) -> None:
    booking_id = _book_outsider(world_a)
    api = ApiClient(world_a.tutor)
    monday = str(last_monday())
    calendar = api.get("timetable/calendar", start=monday, end=monday).json()
    by_slot = {o["slot_id"]: o for o in calendar["occurrences"]}
    assert set(by_slot) == {str(world_a.weekly_slot.id), str(world_a.other_weekly_slot.id)}
    assert by_slot[str(world_a.weekly_slot.id)]["own_group_count"] == 1
    assert by_slot[str(world_a.other_weekly_slot.id)]["own_group_count"] == 0
    roster = api.get(f"timetable/occurrences/{world_a.other_weekly_slot.id}/{monday}").json()
    entry = next(e for e in roster["entries"] if e["booking_id"] == booking_id)
    assert entry["is_own_group"] is False
    assert entry["can_mark"] is False
    denied = api.put(f"bookings/{booking_id}/attendance", {"present": True})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "attendance.not_your_slot"


def test_tutor_reports_cover_whole_school(world_a: SchoolWorld) -> None:
    listed = ids(ApiClient(world_a.tutor).get("reports/students-without-active-assignment").json())
    assert str(world_a.other_student.id) in listed
    assert ApiClient(world_a.tutor).get("reports/assignments.csv").status_code == 403


def test_role_migration_matches_templates() -> None:
    import importlib

    from ipa.core.permissions import ROLE_TEMPLATES

    migration = importlib.import_module("ipa.accounts.migrations.0005_upload_clean_roles")
    for template, spec in ROLE_TEMPLATES.items():
        expected = sorted(str(p) for p in spec["permissions"])  # type: ignore[attr-defined]
        assert expected == sorted(migration.SYSTEM_ROLES[template.value]), template


def test_admin_sees_everything_in_school(world_a: SchoolWorld) -> None:
    api = ApiClient(world_a.admin)
    assert api.get("assignments").json()["count"] == 2
    assert api.get("users").json()["count"] == 7
    assert api.get("audit-events").status_code == 200


def test_system_roles_are_immutable_and_custom_roles_work(world_a: SchoolWorld) -> None:
    api = ApiClient(world_a.admin)
    assert api.patch(f"roles/{world_a.roles['TEACHER'].id}", {"permissions": []}).status_code == 403
    created = api.post(
        "roles",
        {
            "code": "COORDINATION",
            "name": "Coordinació",
            "permissions": ["assignments.view.all", "reports.view.all"],
        },
    )
    assert created.status_code == 201
    unknown = api.post("roles", {"code": "BAD", "name": "Bad", "permissions": ["root.all"]})
    assert unknown.status_code == 422
    role_id = created.json()["id"]
    assert (
        api.put(f"users/{world_a.other_teacher.id}/roles", {"role_ids": [role_id]}).status_code
        == 200
    )
    coordinator = ApiClient(world_a.other_teacher)
    assert coordinator.get("assignments").json()["count"] == 2
    assert coordinator.get("users").status_code == 403


def test_admin_cannot_remove_own_admin_role(world_a: SchoolWorld) -> None:
    api = ApiClient(world_a.admin)
    response = api.put(
        f"users/{world_a.admin.id}/roles", {"role_ids": [str(world_a.roles["TEACHER"].id)]}
    )
    assert response.status_code == 422
    assert api.post(f"users/{world_a.admin.id}/deactivate").status_code == 422


def test_permission_changes_apply_immediately(world_a: SchoolWorld) -> None:
    teacher = ApiClient(world_a.teacher)
    assert teacher.get("assignments").status_code == 200
    ApiClient(world_a.admin).put(
        f"users/{world_a.teacher.id}/roles", {"role_ids": [str(world_a.roles["STUDENT"].id)]}
    )
    listed = teacher.get("assignments").json()["items"]
    assert listed == []  # now only "own" scope, and a teacher has no own assignments
