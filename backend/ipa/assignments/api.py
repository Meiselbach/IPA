from __future__ import annotations

import datetime as dt
import uuid

from django.db.models import Count, Prefetch, Q
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Query, Router, Status

from ipa.academics.models import GroupMembership
from ipa.academics.selectors import tutored_student_ids
from ipa.activities.models import Activity, ActivitySession
from ipa.activities.selectors import teacher_space_ids
from ipa.assignments import selectors, services
from ipa.assignments.models import Assignment, Attendance, Enrollment
from ipa.assignments.schemas import (
    AssignmentIn,
    AssignmentOut,
    AttendanceIn,
    BoardOut,
    EnrollmentOut,
    NotesIn,
    PlacementIn,
    RosterOut,
    StudentScheduleOut,
)
from ipa.audit import services as audit
from ipa.core.errors import BusinessRuleViolation, NotFound
from ipa.core.ordering import by_text
from ipa.core.permissions import Perm, Scope
from ipa.core.schemas import ERRORS, OkOut, Page, PageParams, paginate
from ipa.core.security import Principal, principal, requires
from ipa.core.tenancy import require_school_id
from ipa.schools.models import School, TimeSlot
from ipa.spaces.models import Space

router = Router()
enrollments_router = Router()
schedule_router = Router()

VIEW = (
    Perm.ASSIGNMENTS_VIEW_OWN,
    Perm.ASSIGNMENTS_VIEW_TAUGHT,
    Perm.ASSIGNMENTS_VIEW_GROUP,
    Perm.ASSIGNMENTS_VIEW_ALL,
)
SCHEDULE_VIEW = (Perm.SCHEDULE_VIEW_TAUGHT, Perm.SCHEDULE_VIEW_GROUP, Perm.SCHEDULE_VIEW_ALL)


def _school() -> School:
    return School.objects.get(pk=require_school_id())


def _detail(caller: Principal, assignment_id: uuid.UUID) -> dict[str, object]:
    assignment = get_object_or_404(
        selectors.with_details(selectors.scoped(caller, "assignments.view")), pk=assignment_id
    )
    return selectors.assignment_payload(assignment, include_notes=selectors.can_see_notes(caller))


# ============================================================================ assignments


@router.get("", response={200: Page[AssignmentOut], **ERRORS})
@requires(*VIEW)
def list_assignments(
    request: HttpRequest,
    page: Query[PageParams],
    student_id: uuid.UUID | None = None,
    status: str | None = None,
    activity_id: uuid.UUID | None = None,
    group_id: uuid.UUID | None = None,
    academic_year_id: uuid.UUID | None = None,
    term_id: uuid.UUID | None = None,
    search: str | None = None,
) -> dict[str, object]:
    caller = principal(request)
    qs = selectors.filter_assignments(
        selectors.scoped(caller, "assignments.view"),
        student_id=student_id,
        statuses=[s for s in (status or "").split(",") if s],
        activity_id=activity_id,
        group_id=group_id,
        academic_year_id=academic_year_id,
        term_id=term_id,
        search=search,
    )
    result = paginate(selectors.with_details(qs).order_by("-assigned_at", "id"), page)
    notes = selectors.can_see_notes(caller)
    result["items"] = [
        selectors.assignment_payload(a, include_notes=notes)
        for a in result["items"]  # type: ignore[attr-defined]
    ]
    if student_id and student_id != caller.user_id:
        audit.record(
            "student.history_viewed", request=request, target_type="user", target_id=student_id
        )
    return result


@router.get("/{uuid:assignment_id}", response={200: AssignmentOut, **ERRORS})
@requires(*VIEW)
def get_assignment(request: HttpRequest, assignment_id: uuid.UUID) -> dict[str, object]:
    return _detail(principal(request), assignment_id)


@router.post("", response={201: AssignmentOut, **ERRORS})
@requires(Perm.ASSIGNMENTS_CREATE_GROUP, Perm.ASSIGNMENTS_CREATE_ALL)
def create_assignment(request: HttpRequest, payload: AssignmentIn) -> Status:
    caller = principal(request)
    assignment = services.create_assignment(caller, **payload.dict())
    return Status(201, _detail(caller, assignment.id))


@router.patch("/{uuid:assignment_id}/notes", response={200: AssignmentOut, **ERRORS})
@requires(
    Perm.ASSIGNMENTS_CREATE_GROUP,
    Perm.ASSIGNMENTS_CREATE_ALL,
    Perm.ASSIGNMENTS_CLOSE_TAUGHT,
    Perm.ASSIGNMENTS_CLOSE_ALL,
)
def update_notes(request: HttpRequest, assignment_id: uuid.UUID, payload: NotesIn) -> dict:
    caller = principal(request)
    services.update_notes(caller, assignment_id, payload.notes)
    return _detail(caller, assignment_id)


@router.post("/{uuid:assignment_id}/start", response={200: AssignmentOut, **ERRORS})
@requires(Perm.ASSIGNMENTS_START_GROUP, Perm.ASSIGNMENTS_START_ALL)
def start_assignment(request: HttpRequest, assignment_id: uuid.UUID) -> dict[str, object]:
    caller = principal(request)
    services.start_assignment(caller, assignment_id)
    return _detail(caller, assignment_id)


@router.post("/{uuid:assignment_id}/complete", response={200: AssignmentOut, **ERRORS})
@requires(Perm.ASSIGNMENTS_CLOSE_TAUGHT, Perm.ASSIGNMENTS_CLOSE_ALL)
def complete_assignment(request: HttpRequest, assignment_id: uuid.UUID) -> dict[str, object]:
    caller = principal(request)
    services.close_assignment(caller, assignment_id, completed=True)
    return _detail(caller, assignment_id)


@router.post("/{uuid:assignment_id}/incomplete", response={200: AssignmentOut, **ERRORS})
@requires(Perm.ASSIGNMENTS_CLOSE_TAUGHT, Perm.ASSIGNMENTS_CLOSE_ALL)
def incomplete_assignment(request: HttpRequest, assignment_id: uuid.UUID) -> dict[str, object]:
    caller = principal(request)
    services.close_assignment(caller, assignment_id, completed=False)
    return _detail(caller, assignment_id)


# ============================================================================ enrollments


@enrollments_router.post("", response={201: EnrollmentOut, **ERRORS})
@requires(Perm.ENROLLMENTS_SELF, Perm.ENROLLMENTS_MANAGE_ALL)
def place(request: HttpRequest, payload: PlacementIn) -> Status:
    enrollment = services.place(principal(request), school=_school(), **payload.dict())
    return Status(201, enrollment)


@enrollments_router.delete("/{uuid:enrollment_id}", response={200: OkOut, **ERRORS})
@requires(Perm.ENROLLMENTS_SELF, Perm.ENROLLMENTS_MANAGE_ALL)
def remove(request: HttpRequest, enrollment_id: uuid.UUID) -> OkOut:
    services.remove_placement(principal(request), enrollment_id)
    return OkOut()


@enrollments_router.put("/{uuid:enrollment_id}/attendance/{date}", response={200: OkOut, **ERRORS})
@requires(Perm.ATTENDANCE_MARK_TAUGHT, Perm.ATTENDANCE_MARK_ALL)
def set_attendance(
    request: HttpRequest, enrollment_id: uuid.UUID, date: dt.date, payload: AttendanceIn
) -> OkOut:
    services.set_attendance(
        principal(request),
        school=_school(),
        enrollment_id=enrollment_id,
        date=date,
        present=payload.present,
        kind=Attendance.Kind.CLASS,
    )
    return OkOut()


@enrollments_router.put("/{uuid:enrollment_id}/presence/{date}", response={200: OkOut, **ERRORS})
@requires(Perm.PRESENCE_CHECK_GROUP, Perm.PRESENCE_CHECK_ALL)
def set_presence(
    request: HttpRequest, enrollment_id: uuid.UUID, date: dt.date, payload: AttendanceIn
) -> OkOut:
    services.set_attendance(
        principal(request),
        school=_school(),
        enrollment_id=enrollment_id,
        date=date,
        present=payload.present,
        kind=Attendance.Kind.PRESENCE,
    )
    return OkOut()


# ============================================================================ timetable


def _week(school: School, week: dt.date | None) -> tuple[dt.date, list[dict[str, object]]]:
    anchor = week or services.school_today(school)
    monday = anchor - dt.timedelta(days=anchor.weekday())
    days = [{"weekday": d, "date": monday + dt.timedelta(days=d)} for d in school.teaching_weekdays]
    return monday, days


def _slot(slot: TimeSlot) -> dict[str, object]:
    return {
        "id": slot.id,
        "name": slot.name,
        "start_time": slot.start_time,
        "end_time": slot.end_time,
    }


def _activity(activity: Activity) -> dict[str, object]:
    return {
        "id": activity.id,
        "title": activity.title,
        "status": activity.status,
        "ambit": {
            "id": activity.ambit.id,
            "name": activity.ambit.name,
            "color": activity.ambit.color,
        },
        "space": {"id": activity.space.id, "name": activity.space.name} if activity.space else None,
        "academic_year": {"id": activity.academic_year.id, "name": activity.academic_year.name},
    }


@schedule_router.get("/me", response={200: StudentScheduleOut, **ERRORS})
@requires(Perm.ENROLLMENTS_SELF)
def my_schedule(request: HttpRequest, week: dt.date | None = None) -> dict[str, object]:
    caller = principal(request)
    school = _school()
    monday, days = _week(school, week)
    date_by_weekday = {d["weekday"]: d["date"] for d in days}
    open_assignments = list(
        selectors.with_details(
            Assignment.objects.filter(
                student_id=caller.user_id, status__in=Assignment.OPEN_STATUSES
            )
        ).order_by("-assigned_at")
    )
    enrollments = list(
        Enrollment.objects.filter(
            student_id=caller.user_id, removed_at__isnull=True
        ).select_related(
            "activity__ambit", "activity__space", "activity__academic_year", "session__space"
        )
    )
    attended = set(
        Attendance.objects.filter(
            enrollment__in=enrollments,
            kind=Attendance.Kind.CLASS,
            date__in=list(date_by_weekday.values()),
        ).values_list("enrollment_id", "date")
    )
    activity_ids = [a.activity_id for a in open_assignments]
    counts = services.occupancy(activity_ids)
    capacities = {
        (s.activity_id, s.weekday, s.time_slot_id): (s.space.capacity if s.space else None)
        for s in ActivitySession.objects.filter(activity_id__in=activity_ids).select_related(
            "space"
        )
    }
    slots = list(TimeSlot.objects.filter(is_active=True))
    occupancy = []
    for assignment in open_assignments:
        default_capacity = assignment.activity.space.capacity if assignment.activity.space else None
        for day in days:
            for slot in slots:
                key = (assignment.activity_id, int(day["weekday"]), slot.id)  # type: ignore[call-overload]
                occupancy.append(
                    {
                        "activity_id": assignment.activity_id,
                        "weekday": day["weekday"],
                        "time_slot_id": slot.id,
                        "enrolled": counts.get(key, 0),
                        "capacity": capacities.get(key, default_capacity),
                    }
                )
    return {
        "week_start": monday,
        "days": days,
        "time_slots": [_slot(s) for s in slots],
        "placements": [
            {
                "enrollment_id": e.id,
                "assignment_id": e.assignment_id,
                "weekday": e.weekday,
                "date": date_by_weekday.get(e.weekday, monday + dt.timedelta(days=e.weekday)),
                "time_slot_id": e.time_slot_id,
                "activity": _activity(e.activity),
                "space": {"id": e.session.space.id, "name": e.session.space.name}
                if e.session.space
                else None,
                "attended": (e.id, date_by_weekday.get(e.weekday)) in attended,
            }
            for e in enrollments
        ],
        "assignments": [
            selectors.assignment_payload(a, include_notes=False) for a in open_assignments
        ],
        "occupancy": occupancy,
    }


@schedule_router.get("/board", response={200: BoardOut, **ERRORS})
@requires(*SCHEDULE_VIEW)
def board(request: HttpRequest, week: dt.date | None = None) -> dict[str, object]:
    caller = principal(request)
    school = _school()
    monday, days = _week(school, week)
    condition = selectors.sessions_in_schedule_scope(caller)
    sessions = ActivitySession.objects.filter(
        Q(activity__status=Activity.Status.PUBLISHED)
        | Q(enrollments__removed_at__isnull=True, enrollments__isnull=False)
    )
    if condition is not None:
        sessions = sessions.filter(condition)
    tutee_filter = (
        Q(enrollments__student_id__in=tutored_student_ids(caller.user_id))
        if Scope.ALL not in caller.scopes("schedule.view")
        and Scope.TAUGHT not in caller.scopes("schedule.view")
        else Q()
    )
    sessions = (
        ActivitySession.objects.filter(pk__in=sessions.values("pk"))
        .select_related("activity__ambit", "activity__space", "activity__academic_year", "space")
        .annotate(
            enrolled_count=Count(
                "enrollments", filter=Q(enrollments__removed_at__isnull=True), distinct=True
            ),
            visible_count=Count(
                "enrollments",
                filter=Q(enrollments__removed_at__isnull=True) & tutee_filter,
                distinct=True,
            ),
        )
        .order_by("weekday", "time_slot__start_time", by_text("activity__title"))
    )
    my_spaces = set(teacher_space_ids(caller.user_id).values_list("space_id", flat=True))
    if Scope.ALL in caller.scopes("schedule.view"):
        spaces = list(Space.objects.all())
    else:
        space_ids = {s.space_id for s in sessions if s.space_id} | my_spaces
        spaces = list(Space.objects.filter(pk__in=space_ids))
    return {
        "week_start": monday,
        "days": days,
        "time_slots": [_slot(s) for s in TimeSlot.objects.filter(is_active=True)],
        "spaces": [
            {
                "id": s.id,
                "name": s.name,
                "position": s.position,
                "is_available": s.is_available,
                "assigned_to_me": s.id in my_spaces,
            }
            for s in spaces
        ],
        "sessions": [
            {
                "id": s.id,
                "activity": _activity(s.activity),
                "weekday": s.weekday,
                "time_slot_id": s.time_slot_id,
                "space": {"id": s.space.id, "name": s.space.name} if s.space else None,
                "status": s.status,
                "enrolled_count": s.enrolled_count,
                "visible_count": s.visible_count,
            }
            for s in sessions
        ],
    }


@schedule_router.get("/sessions/{uuid:session_id}/roster", response={200: RosterOut, **ERRORS})
@requires(*SCHEDULE_VIEW)
def roster(request: HttpRequest, session_id: uuid.UUID, date: dt.date) -> dict[str, object]:
    caller = principal(request)
    base = ActivitySession.objects.select_related(
        "activity__ambit", "activity__space", "activity__academic_year", "space", "time_slot"
    )
    condition = selectors.sessions_in_schedule_scope(caller)
    visible = base if condition is None else base.filter(condition).distinct()
    session = visible.filter(pk=session_id).first()
    if session is None:
        raise NotFound("session.not_found")
    if date.weekday() != session.weekday:
        raise BusinessRuleViolation("attendance.wrong_weekday")

    taught_scope = selectors.sessions_in_schedule_scope_taught(caller)
    session_is_taught = (
        taught_scope is not None and base.filter(taught_scope, pk=session.pk).exists()
    )
    student_filter = selectors.roster_student_filter(caller, session_is_taught)
    enrollments = Enrollment.objects.filter(session=session, removed_at__isnull=True)
    if student_filter is not None:
        enrollments = enrollments.filter(student_filter)
    enrollments = (
        enrollments.select_related("student", "assignment", "session")
        .prefetch_related(
            Prefetch(
                "student__group_memberships",
                queryset=GroupMembership.objects.select_related("group").filter(
                    group__academic_year__is_current=True
                ),
                to_attr="current_memberships",
            )
        )
        .order_by(by_text("student__full_name"))
    )
    marks = set(
        Attendance.objects.filter(enrollment__in=enrollments, date=date).values_list(
            "enrollment_id", "kind"
        )
    )
    tutees = set(tutored_student_ids(caller.user_id).values_list("student_id", flat=True))
    mark_scopes = caller.scopes("attendance.mark")
    check_scopes = caller.scopes("presence.check")
    can_mark = Scope.ALL in mark_scopes or (Scope.TAUGHT in mark_scopes and session_is_taught)
    audit.record(
        "session.roster_viewed",
        request=request,
        target_type="session",
        target_id=session.id,
        metadata={"date": date.isoformat()},
    )
    return {
        "session_id": session.id,
        "activity": _activity(session.activity),
        "weekday": session.weekday,
        "date": date,
        "time_slot": _slot(session.time_slot),
        "space": {"id": session.space.id, "name": session.space.name} if session.space else None,
        "entries": [
            {
                "enrollment_id": e.id,
                "student": {
                    "id": e.student.id,
                    "full_name": e.student.full_name,
                    "email": e.student.email,
                    "groups": [m.group.name for m in getattr(e.student, "current_memberships", [])],
                },
                "assignment_id": e.assignment_id,
                "assignment_status": e.assignment.status,
                "class_attended": (e.id, Attendance.Kind.CLASS) in marks,
                "presence_checked": (e.id, Attendance.Kind.PRESENCE) in marks,
                "can_mark_attendance": can_mark and e.assignment.is_open,
                "can_check_presence": e.assignment.is_open
                and (
                    Scope.ALL in check_scopes
                    or (Scope.GROUP in check_scopes and e.student_id in tutees)
                ),
            }
            for e in enrollments
        ],
    }
