"""IPA business rules of the reference branch `codex/upload-clean` through the API
(docs/migration/upload-clean-delta.md)."""

from __future__ import annotations

import csv
import datetime as dt
import io

import pytest
from openpyxl import Workbook, load_workbook

from ipa.audit.models import AuditEvent
from ipa.core.owner import owner_mode
from ipa.core.tenancy import school_context
from ipa.notifications.models import Notification
from ipa.scheduling.models import Booking
from tests.conftest import ApiClient, SchoolWorld, last_monday, next_monday

pytestmark = pytest.mark.django_db


def book(api: ApiClient, world: SchoolWorld, date: dt.date, **extra: object) -> object:
    return api.post("bookings", {"slot_id": str(world.weekly_slot.id), "date": str(date), **extra})


def notification_types(api: ApiClient) -> list[str]:
    return [n["type"] for n in api.get("notifications").json()["items"]]


# ------------------------------------------------------------------ proposals (activities)


def test_proposal_lifecycle_only_teachers_start(world_a: SchoolWorld) -> None:
    teacher = ApiClient(world_a.teacher)
    created = teacher.post(
        "activities",
        {
            "title": "Hort escolar",
            "ambit_id": str(world_a.ambit.id),
            "academic_year_id": str(world_a.year.id),
        },
    ).json()
    status = f"activities/{created['id']}/status"
    no_room = teacher.post(status, {"status": "PROPOSED"})
    assert no_room.json()["error"]["code"] == "activity.space_required"
    teacher.patch(f"activities/{created['id']}", {"space_id": str(world_a.space.id)})
    assert teacher.post(status, {"status": "PROPOSED"}).json()["status"] == "PROPOSED"
    # The administration can manage proposals but only a teacher moves them to "En curs".
    admin = ApiClient(world_a.admin)
    denied = admin.post(status, {"status": "IN_PROGRESS"})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "activity.start_teacher_only"
    assert teacher.post(status, {"status": "IN_PROGRESS"}).json()["status"] == "IN_PROGRESS"
    skipped = teacher.post(status, {"status": "PROPOSED"})
    assert skipped.json()["error"]["code"] == "activity.invalid_transition"
    assert admin.post(status, {"status": "COMPLETED"}).json()["status"] == "COMPLETED"
    assert teacher.patch(f"activities/{created['id']}", {"title": "X"}).status_code == 422


def test_drafts_cannot_be_assigned(world_a: SchoolWorld) -> None:
    response = ApiClient(world_a.admin).post(
        "assignments", {"student_id": str(world_a.student.id), "activity_id": str(world_a.draft.id)}
    )
    assert response.json()["error"]["code"] == "assignment.activity_not_available"


def test_a_la_carta_exists_per_ambit_and_follows_it(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    listed = admin.get("activities", academic_year_id=str(world_a.year.id)).json()
    a_la_carta = [a for a in listed if a["is_a_la_carta"]]
    ambits = admin.get("school/ambits").json()
    assert {a["ambit"]["id"] for a in a_la_carta} == {a["id"] for a in ambits}
    assert all(a["status"] == "IN_PROGRESS" and a["space"] is None for a in a_la_carta)
    # A new àmbit gets its own A la carta; renaming the àmbit renames it.
    new = admin.post("school/ambits", {"name": "Àmbit esportiu", "color": "#DC2626"}).json()
    titles = {a["title"] for a in admin.get("activities", ambit_id=new["id"]).json()}
    assert titles == {"A la carta — Àmbit esportiu"}
    admin.patch(f"school/ambits/{new['id']}", {"name": "Educació física"})
    titles = {a["title"] for a in admin.get("activities", ambit_id=new["id"]).json()}
    assert titles == {"A la carta — Educació física"}
    # It cannot be deleted, and teachers cannot edit it.
    fixed = admin.delete(f"activities/{world_a.a_la_carta.id}")
    assert fixed.json()["error"]["code"] == "activity.a_la_carta_fixed"
    teacher_view = ApiClient(world_a.teacher).get(f"activities/{world_a.a_la_carta.id}").json()
    assert teacher_view["can_manage"] is False


def test_assigning_again_returns_the_open_assignment(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    again = admin.post(
        "assignments",
        {"student_id": str(world_a.student.id), "activity_id": str(world_a.activity.id)},
    )
    assert again.status_code == 201
    assert again.json()["id"] == str(world_a.assignment.id)
    admin.post(f"assignments/{world_a.assignment.id}/complete")
    closed = admin.post(
        "assignments",
        {"student_id": str(world_a.student.id), "activity_id": str(world_a.activity.id)},
    )
    assert closed.status_code == 409
    assert closed.json()["error"]["code"] == "assignment.duplicate"


def test_only_students_receive_assignments_and_are_notified(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    teacher_target = admin.post(
        "assignments",
        {"student_id": str(world_a.teacher.id), "activity_id": str(world_a.activity.id)},
    )
    assert teacher_target.status_code == 404
    created = admin.post(
        "assignments",
        {"student_id": str(world_a.other_student.id), "activity_id": str(world_a.activity.id)},
    )
    assert created.status_code == 201
    assert created.json()["status"] == "IN_PROGRESS"
    notes = ApiClient(world_a.other_student).get("notifications").json()["items"]
    assert notes[0]["type"] == "ASSIGNMENT_CREATED"
    assert notes[0]["params"]["activity_title"] == "Robòtica"


# ------------------------------------------------------------------ bookings (students)


def test_student_books_a_room_and_decides_the_proposal_later(world_a: SchoolWorld) -> None:
    student = ApiClient(world_a.student)
    monday = next_monday()
    created = book(student, world_a, monday)
    assert created.status_code == 201
    assert created.json()["proposal"] is None
    calendar = student.get("timetable/calendar", start=str(monday), end=str(monday)).json()
    mine = next(o for o in calendar["occurrences"] if o["slot_id"] == str(world_a.weekly_slot.id))
    assert mine["my_booking"]["id"] == created.json()["id"]
    assert mine["can_book"] is False
    assert mine["occupancy"] == 1
    # The other room at the same time is blocked too: one booking per time slot.
    other = next(
        o for o in calendar["occurrences"] if o["slot_id"] == str(world_a.other_weekly_slot.id)
    )
    assert other["can_book"] is False
    taken = student.post(
        "bookings", {"slot_id": str(world_a.other_weekly_slot.id), "date": str(monday)}
    )
    assert taken.status_code == 409
    assert taken.json()["error"]["code"] == "booking.time_taken"
    # Attach the proposal later; a proposal of another room is refused.
    wrong = student.patch(
        f"bookings/{created.json()['id']}", {"assignment_id": str(world_a.other_assignment.id)}
    )
    assert wrong.status_code == 404  # not the student's proposal
    attached = student.patch(
        f"bookings/{created.json()['id']}", {"assignment_id": str(world_a.assignment.id)}
    )
    assert attached.json()["proposal"]["title"] == "Robòtica"
    assert student.delete(f"bookings/{created.json()['id']}").status_code == 200
    assert book(student, world_a, monday).status_code == 201  # the slot is free again


def test_booking_date_rules(world_a: SchoolWorld) -> None:
    student = ApiClient(world_a.student)
    past = book(student, world_a, last_monday() - dt.timedelta(days=7))
    assert past.json()["error"]["code"] == "booking.past_date"
    tuesday = book(student, world_a, next_monday() + dt.timedelta(days=1))
    assert tuesday.json()["error"]["code"] == "booking.wrong_weekday"
    # The fixture booking is in the past: the student can no longer cancel it.
    cancel = student.delete(f"bookings/{world_a.booking.id}")
    assert cancel.json()["error"]["code"] == "booking.past_date"


def test_capacity_is_always_enforced(world_a: SchoolWorld) -> None:
    monday = next_monday()
    assert book(ApiClient(world_a.student), world_a, monday).status_code == 201
    assert book(ApiClient(world_a.other_student), world_a, monday).status_code == 201
    full = book(ApiClient(world_a.outsider_student), world_a, monday)  # capacity 2
    assert full.status_code == 409
    assert full.json()["error"]["code"] == "booking.full"


def test_proposal_must_belong_to_the_room(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    second = admin.post(
        "assignments",
        {"student_id": str(world_a.student.id), "activity_id": str(world_a.other_activity.id)},
    ).json()
    wrong = book(ApiClient(world_a.student), world_a, next_monday(), assignment_id=second["id"])
    assert wrong.json()["error"]["code"] == "booking.proposal_not_in_room"


def test_tutor_limits_the_rooms_a_student_can_book(world_a: SchoolWorld) -> None:
    tutor = ApiClient(world_a.tutor)
    access = tutor.put(
        f"space-access/{world_a.student.id}", {"space_ids": [str(world_a.other_space.id)]}
    )
    assert access.json()["spaces"] == [{"id": str(world_a.other_space.id), "name": "Biblioteca"}]
    student = ApiClient(world_a.student)
    refused = book(student, world_a, next_monday())
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "booking.room_not_assigned"
    calendar = student.get(
        "timetable/calendar", start=str(next_monday()), end=str(next_monday())
    ).json()
    assert {o["space"]["name"] for o in calendar["occurrences"]} == {"Biblioteca"}
    # Only for the tutor's own group.
    other = tutor.put(f"space-access/{world_a.outsider_student.id}", {"space_ids": []})
    assert other.status_code == 403
    assert other.json()["error"]["code"] == "student.out_of_scope"


def test_bookings_only_in_the_students_school_year(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    admin.delete(f"groups/{world_a.group.id}/students/{world_a.student.id}")
    refused = book(ApiClient(world_a.student), world_a, next_monday())
    assert refused.json()["error"]["code"] == "booking.other_year"


# ------------------------------------------------------------------ attendance (teachers)


def test_teacher_attendance_counts_hours(world_a: SchoolWorld) -> None:
    teacher = ApiClient(world_a.teacher)
    path = f"bookings/{world_a.booking.id}/attendance"
    assert teacher.put(path, {"present": True}).json()["attended"] is True
    detail = teacher.get(f"assignments/{world_a.assignment.id}").json()
    assert detail["class_count"] == 1
    assert detail["minutes"] == 90
    assert detail["started_at"] is not None
    assert teacher.put(path, {"present": False}).json()["attended"] is False
    detail = teacher.get(f"assignments/{world_a.assignment.id}").json()
    assert detail["class_count"] == 0
    assert detail["started_at"] is None
    assert detail["status"] == "IN_PROGRESS"


def test_teacher_picks_the_proposal_when_it_is_pending(world_a: SchoolWorld) -> None:
    with owner_mode(), school_context(world_a.school.id):
        pending = Booking.objects.create(
            student=world_a.other_student,
            slot=world_a.weekly_slot,
            time_slot=world_a.slot,
            date=last_monday(),
            booked_by=world_a.other_student,
        )
    teacher = ApiClient(world_a.teacher)
    roster = teacher.get(f"timetable/occurrences/{world_a.weekly_slot.id}/{last_monday()}").json()
    entry = next(e for e in roster["entries"] if e["booking_id"] == str(pending.id))
    titles = {o["title"] for o in entry["options"]}
    # Proposals of this room and the A la carta of the room's àmbit.
    assert titles == {"Robòtica", world_a.a_la_carta.title}
    missing = teacher.put(f"bookings/{pending.id}/attendance", {"present": True})
    assert missing.json()["error"]["code"] == "booking.proposal_required"
    other_room = teacher.put(
        f"bookings/{pending.id}/attendance",
        {"present": True, "activity_id": str(world_a.other_activity.id)},
    )
    assert other_room.json()["error"]["code"] == "booking.proposal_not_in_room"
    done = teacher.put(
        f"bookings/{pending.id}/attendance",
        {"present": True, "activity_id": str(world_a.a_la_carta.id)},
    ).json()
    assert done["attended"] is True
    assert done["proposal"]["is_a_la_carta"] is True
    assigned = ApiClient(world_a.other_student).get("assignments").json()["items"]
    assert [a["activity"]["title"] for a in assigned] == [world_a.a_la_carta.title]


def test_only_the_slot_teacher_or_substitute_takes_attendance(world_a: SchoolWorld) -> None:
    path = f"bookings/{world_a.booking.id}/attendance"
    other = ApiClient(world_a.other_teacher).put(path, {"present": True})
    assert other.status_code == 404
    tutor = ApiClient(world_a.tutor).put(path, {"present": True})
    assert tutor.status_code == 403  # sees the roster, is not the slot's teacher
    assert tutor.json()["error"]["code"] == "attendance.not_your_slot"
    ApiClient(world_a.admin).put(
        "timetable/overrides",
        {
            "slot_id": str(world_a.weekly_slot.id),
            "date": str(last_monday()),
            "substitute_id": str(world_a.other_teacher.id),
        },
    )
    assert ApiClient(world_a.teacher).put(path, {"present": True}).status_code == 404
    assert ApiClient(world_a.other_teacher).put(path, {"present": True}).status_code == 200
    assert ApiClient(world_a.admin).put(path, {"present": False}).status_code == 200


def test_attendance_not_in_the_future(world_a: SchoolWorld) -> None:
    booking = book(ApiClient(world_a.student), world_a, next_monday()).json()
    response = ApiClient(world_a.teacher).put(
        f"bookings/{booking['id']}/attendance",
        {"present": True, "assignment_id": str(world_a.assignment.id)},
    )
    assert response.json()["error"]["code"] == "attendance.date_out_of_range"


def test_closing_keeps_history_and_frees_future_bookings(world_a: SchoolWorld) -> None:
    teacher = ApiClient(world_a.teacher)
    teacher.put(f"bookings/{world_a.booking.id}/attendance", {"present": True})
    future = book(
        ApiClient(world_a.student),
        world_a,
        next_monday(),
        assignment_id=str(world_a.assignment.id),
    ).json()
    closed = teacher.post(f"assignments/{world_a.assignment.id}/incomplete").json()
    assert closed["status"] == "INCOMPLETE"
    assert closed["class_count"] == 1  # history survives
    assert teacher.post(f"assignments/{world_a.assignment.id}/complete").status_code == 422
    unmark = teacher.put(f"bookings/{world_a.booking.id}/attendance", {"present": False})
    assert unmark.json()["error"]["code"] == "attendance.assignment_closed"
    student = ApiClient(world_a.student)
    calendar = student.get("timetable/calendar", start=str(next_monday()), end=str(next_monday()))
    mine = next(o for o in calendar.json()["occurrences"] if o["my_booking"])
    assert mine["my_booking"]["id"] == future["id"]
    assert mine["my_booking"]["proposal"] is None  # pending again
    assert "ASSIGNMENT_INCOMPLETE" in notification_types(student)


# ------------------------------------------------------------------ closures and substitutions


def test_closure_cancels_bookings_and_notifies(world_a: SchoolWorld) -> None:
    student = ApiClient(world_a.student)
    booking = book(student, world_a, next_monday()).json()
    closure = ApiClient(world_a.admin).post(
        "timetable/closures",
        {
            "space_id": str(world_a.space.id),
            "date": str(next_monday()),
            "time_slot_id": str(world_a.slot.id),
            "reason": "Manteniment",
        },
    )
    assert closure.status_code == 201
    assert closure.json()["cancelled_bookings"] == 1
    assert "SCHEDULE_CANCELLED" in notification_types(student)
    calendar = student.get("timetable/calendar", start=str(next_monday()), end=str(next_monday()))
    occurrence = next(
        o for o in calendar.json()["occurrences"] if o["slot_id"] == str(world_a.weekly_slot.id)
    )
    assert occurrence["is_closed"] is True
    assert occurrence["closure_reason"] == "Manteniment"
    assert occurrence["my_booking"] is None
    again = book(student, world_a, next_monday())
    assert again.json()["error"]["code"] == "booking.closed"
    with owner_mode():
        cancelled = Booking.unscoped.get(pk=booking["id"])
        assert cancelled.cancel_reason == Booking.CancelReason.CLOSURE


def test_substitution_notifies_and_moves_the_slot(world_a: SchoolWorld) -> None:
    student = ApiClient(world_a.student)
    book(student, world_a, next_monday())
    saved = ApiClient(world_a.admin).put(
        "timetable/overrides",
        {
            "slot_id": str(world_a.weekly_slot.id),
            "date": str(next_monday()),
            "substitute_id": str(world_a.other_teacher.id),
        },
    )
    assert saved.json()["affected_bookings"] == 1
    assert "TEACHER_SUBSTITUTION" in notification_types(student)
    range_ = {"start": str(next_monday()), "end": str(next_monday())}
    substitute = ApiClient(world_a.other_teacher).get("timetable/calendar", **range_).json()
    covered = next(
        o for o in substitute["occurrences"] if o["slot_id"] == str(world_a.weekly_slot.id)
    )
    assert covered["is_substitution"] is True
    assert covered["can_open_roster"] is True
    original = ApiClient(world_a.teacher).get("timetable/calendar", **range_).json()
    mine = next(o for o in original["occurrences"] if o["slot_id"] == str(world_a.weekly_slot.id))
    assert mine["can_open_roster"] is False
    no_effect = ApiClient(world_a.admin).put(
        "timetable/overrides",
        {"slot_id": str(world_a.weekly_slot.id), "date": str(next_monday())},
    )
    assert no_effect.json()["error"]["code"] == "override.no_effect"


def test_cancelled_slot_cancels_bookings(world_a: SchoolWorld) -> None:
    book(ApiClient(world_a.student), world_a, next_monday())
    saved = ApiClient(world_a.admin).put(
        "timetable/overrides",
        {"slot_id": str(world_a.weekly_slot.id), "date": str(next_monday()), "is_cancelled": True},
    )
    assert saved.json()["affected_bookings"] == 1
    assert "SCHEDULE_CANCELLED" in notification_types(ApiClient(world_a.student))


# ------------------------------------------------------------------ calendar visibility


def test_calendar_visibility_per_role(world_a: SchoolWorld) -> None:
    range_ = {"start": str(next_monday()), "end": str(next_monday() + dt.timedelta(days=4))}
    teacher = ApiClient(world_a.teacher).get("timetable/calendar", **range_).json()
    assert {o["space"]["name"] for o in teacher["occurrences"]} == {"Laboratori"}
    admin = ApiClient(world_a.admin).get("timetable/calendar", **range_).json()
    assert {o["space"]["name"] for o in admin["occurrences"]} == {"Laboratori", "Biblioteca"}
    assert [d["weekday"] for d in admin["days"]] == [0, 1, 2, 3]  # Monday to Thursday
    too_long = ApiClient(world_a.admin).get(
        "timetable/calendar", start=range_["start"], end=str(next_monday() + dt.timedelta(days=60))
    )
    assert too_long.json()["error"]["code"] == "calendar.invalid_range"
    roster = f"timetable/occurrences/{world_a.weekly_slot.id}/{last_monday()}"
    assert ApiClient(world_a.other_teacher).get(roster).status_code == 404
    assert ApiClient(world_a.student).get(roster).status_code == 403
    tutor_view = ApiClient(world_a.tutor).get(roster).json()
    assert tutor_view["entries"][0]["is_own_group"] is True
    assert tutor_view["entries"][0]["can_mark"] is False


def test_timetable_management(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    duplicate = admin.post(
        "timetable/slots",
        {
            "academic_year_id": str(world_a.year.id),
            "weekday": 0,
            "time_slot_id": str(world_a.slot.id),
            "space_id": str(world_a.space.id),
            "teacher_id": str(world_a.teacher.id),
        },
    )
    assert duplicate.json()["error"]["code"] == "weekly_slot.duplicate"
    generated = admin.post("timetable/slots/generate", {"academic_year_id": str(world_a.year.id)})
    assert generated.json()["created"] == 6  # 2 rooms x Tue-Thu
    slots = admin.get("timetable/slots", academic_year_id=str(world_a.year.id)).json()
    assert len(slots) == 8
    # A slot with bookings is deactivated instead of deleted (history stays).
    assert admin.delete(f"timetable/slots/{world_a.weekly_slot.id}").status_code == 200
    slots = admin.get("timetable/slots", academic_year_id=str(world_a.year.id)).json()
    assert next(s for s in slots if s["id"] == str(world_a.weekly_slot.id))["is_active"] is False
    closure = {
        "space_id": str(world_a.space.id),
        "date": str(next_monday()),
        "time_slot_id": str(world_a.slot.id),
    }
    assert ApiClient(world_a.teacher).post("timetable/closures", closure).status_code == 403


# ------------------------------------------------------------------ student records


def test_record_counts_hours_per_ambit_after_attendance(world_a: SchoolWorld) -> None:
    student = ApiClient(world_a.student)
    before = student.get(f"records/students/{world_a.student.id}").json()
    assert before["summary"]["attended_sessions"] == 0
    ApiClient(world_a.teacher).put(f"bookings/{world_a.booking.id}/attendance", {"present": True})
    record = student.get(f"records/students/{world_a.student.id}").json()
    assert record["summary"]["total_hours"] == 1.5
    assert record["summary"]["by_ambit"][0]["ambit"] == world_a.ambit.name
    assert record["by_course"][0]["course"] == "1r ESO"
    proposal = record["by_course"][0]["proposals"][0]
    assert proposal["sessions"] == 1
    assert proposal["notes"] is None  # staff notes never reach the student
    staff = ApiClient(world_a.admin).get(f"records/students/{world_a.student.id}").json()
    assert staff["by_course"][0]["proposals"][0]["notes"] == "Observació interna"


def test_record_exports(world_a: SchoolWorld) -> None:
    ApiClient(world_a.teacher).put(f"bookings/{world_a.booking.id}/attendance", {"present": True})
    api = ApiClient(world_a.student)
    base = f"/api/v1/records/students/{world_a.student.id}/export"
    pdf = api.client.get(base, {"format": "pdf"})
    assert pdf["Content-Type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    xlsx = api.client.get(base, {"format": "xlsx"})
    workbook = load_workbook(io.BytesIO(xlsx.content))
    assert workbook.sheetnames == ["Alumnes", "Historial", "Expedient"]
    assert workbook["Historial"].max_row == 2
    csv_response = api.client.get(base, {"format": "csv"})
    rows = list(csv.reader(io.StringIO(csv_response.content.decode("utf-8-sig"))))
    assert rows[0][0] == "Tipus"
    assert api.client.get(base, {"format": "exe"}).status_code == 422
    with owner_mode():
        assert AuditEvent.objects.filter(action="student.record_exported").count() == 3


def test_record_access(world_a: SchoolWorld) -> None:
    tutor = ApiClient(world_a.tutor)
    assert tutor.get(f"records/students/{world_a.student.id}").status_code == 200
    other = tutor.get(f"records/students/{world_a.outsider_student.id}")
    assert other.status_code == 403  # visible school-wide, record only for the own group
    assert (
        ApiClient(world_a.student).get(f"records/students/{world_a.other_student.id}").status_code
        == 404
    )
    assert (
        ApiClient(world_a.teacher).get(f"records/students/{world_a.student.id}").status_code == 403
    )


def _template(students: list[list[object]], history: list[list[object]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Alumnes"
    sheet.append(["Nom complet", "Email", "IDALU", "Grup", "Estat"])
    for row in students:
        sheet.append(row)
    hist = workbook.create_sheet("Historial")
    hist.append(["Email", "Data", "Activitat", "Àmbit", "Minuts"])
    for row in history:
        hist.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_xlsx_import_is_all_or_nothing(world_a: SchoolWorld) -> None:
    from django.core.files.uploadedfile import SimpleUploadedFile

    admin = ApiClient(world_a.admin)
    good = _template(
        [["Nova Alumna Prova", "nova.alumna@escola-a.test", "9912345678", "1r A", "Actiu"]],
        [["nova.alumna@escola-a.test", "12/03/2025", "Teatre", "Àmbit artístic", 90]],
    )

    def upload(content: bytes, dry_run: bool) -> dict[str, object]:
        file = SimpleUploadedFile(
            "plantilla.xlsx",
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response = admin.client.post("/api/v1/records/import", {"file": file, "dry_run": dry_run})
        assert response.status_code == 200, response.content
        return response.json()

    preview = upload(good, True)
    assert preview["dry_run"] is True
    assert [r["status"] for r in preview["rows"]] == ["ok", "ok"]
    bad = _template(
        [["X", "not-an-email", "", "9Z", ""]],
        [["nobody@escola-a.test", "yesterday", "Teatre", "", 0]],
    )
    errors = upload(bad, False)
    assert errors["dry_run"] is True
    assert errors["rows"][0]["errors"] == ["email.invalid", "full_name.invalid", "group.unknown"]
    assert set(errors["rows"][1]["errors"]) == {
        "student.not_found",
        "date.invalid",
        "minutes.invalid",
    }
    done = upload(good, False)
    assert done["dry_run"] is False
    found = admin.get("students", search="9912345678").json()["items"]
    assert found[0]["full_name"] == "Nova Alumna Prova"
    record = admin.get(f"records/students/{found[0]['id']}").json()
    assert record["summary"]["total_minutes"] == 90
    assert record["records"][0]["imported"] is True


# ------------------------------------------------------------------ students and school years


def test_tutor_edits_academic_data(world_a: SchoolWorld) -> None:
    tutor = ApiClient(world_a.tutor)
    updated = tutor.patch(f"students/{world_a.outsider_student.id}", {"idalu": "9900000001"})
    assert updated.json()["idalu"] == "9900000001"
    duplicate = tutor.patch(f"students/{world_a.student.id}", {"idalu": "9900000001"})
    assert duplicate.json()["error"]["code"] == "user.idalu_taken"
    withdrawn = tutor.patch(f"students/{world_a.outsider_student.id}", {"active": False})
    assert withdrawn.json()["status"] == "DEACTIVATED"
    assert (
        ApiClient(world_a.teacher)
        .patch(f"students/{world_a.student.id}", {"idalu": "1"})
        .status_code
        == 403
    )
    moved = tutor.post(
        f"groups/{world_a.group.id}/students", {"student_ids": [str(world_a.outsider_student.id)]}
    )
    assert moved.status_code == 200
    other_group = ApiClient(world_a.admin).get(f"groups/{world_a.other_group.id}").json()
    assert other_group["students"] == []  # one group per school year; history kept


def test_promotion_opens_the_next_year(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    start = world_a.year.end_date + dt.timedelta(days=60)
    result = admin.post(
        f"academic-years/{world_a.year.id}/promote",
        {
            "name": "Curs següent",
            "start_date": str(start),
            "end_date": str(start + dt.timedelta(days=300)),
            "excluded_student_ids": [str(world_a.other_student.id)],
        },
    )
    assert result.status_code == 200, result.content
    data = result.json()
    assert data["promoted_students"] == 2
    assert data["withdrawn_students"] == 1
    assert sorted(g["name"] for g in data["groups"]) == ["2n A", "2n B"]
    assert {g["level"] for g in data["groups"]} == {"2n ESO"}
    new_year = data["academic_year"]["id"]
    assert data["academic_year"]["is_current"] is True
    slots = admin.get("timetable/slots", academic_year_id=new_year).json()
    assert len(slots) == 2  # weekly timetable copied
    a_la_carta = [
        a for a in admin.get("activities", academic_year_id=new_year).json() if a["is_a_la_carta"]
    ]
    assert len(a_la_carta) == len(admin.get("school/ambits").json())
    student = admin.get("students", search=world_a.student.email).json()["items"][0]
    assert [g["name"] for g in student["groups"]] == ["2n A"]
    withdrawn = admin.get("students", search=world_a.other_student.email).json()["items"][0]
    assert withdrawn["status"] == "DEACTIVATED"
    # History of the closed year stays attached to the student.
    record = admin.get(f"records/students/{world_a.student.id}").json()
    assert record["by_course"][0]["course"] == "1r ESO"


def test_promotion_finishes_the_last_level(world_a: SchoolWorld) -> None:
    admin = ApiClient(world_a.admin)
    admin.patch(f"groups/{world_a.group.id}", {"level": "4t ESO"})
    start = world_a.year.end_date + dt.timedelta(days=60)
    data = admin.post(
        f"academic-years/{world_a.year.id}/promote",
        {
            "name": "Curs següent",
            "start_date": str(start),
            "end_date": str(start + dt.timedelta(days=300)),
        },
    ).json()
    assert data["finished_students"] == 2
    assert [g["name"] for g in data["groups"]] == ["2n B"]


# ------------------------------------------------------------------ unchanged platform rules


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
    by_status = {row["status"]: row["count"] for row in data["activities_by_status"]}
    assert by_status["DRAFT"] == 1
    assert by_status["IN_PROGRESS"] == 2 + len(ApiClient(world_a.admin).get("school/ambits").json())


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
        {
            "name": "3r A",
            "level": "3r ESO",
            "academic_year_id": year["id"],
            "tutor_id": str(world_a.tutor.id),
        },
    ).json()
    assert group["level"] == "3r ESO"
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
    # A new school year gets its A la carta proposals.
    new_year = admin.get("activities", academic_year_id=year["id"]).json()
    assert new_year
    assert all(a["is_a_la_carta"] for a in new_year)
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


def test_teaching_calendar_shows_only_own_slots_for_a_tutor(world_a: SchoolWorld) -> None:
    """The tutor also teaches: the school-wide view is for tutoring, "mine" for teaching."""
    admin = ApiClient(world_a.admin)
    admin.patch(
        f"timetable/slots/{world_a.other_weekly_slot.id}", {"teacher_id": str(world_a.tutor.id)}
    )
    tutor = ApiClient(world_a.tutor)
    monday = str(next_monday())
    everything = tutor.get("timetable/calendar", start=monday, end=monday).json()
    assert len(everything["occurrences"]) == 2
    own = tutor.get("timetable/calendar", start=monday, end=monday, mine="true").json()
    assert [o["space"]["name"] for o in own["occurrences"]] == ["Biblioteca"]
