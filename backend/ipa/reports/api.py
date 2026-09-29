from __future__ import annotations

import datetime as dt
import uuid

from django.db.models import Count
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from ninja import File, Form, Router, Schema
from ninja.files import UploadedFile

from ipa.academics.selectors import tutored_student_ids
from ipa.accounts.models import User
from ipa.accounts.selectors import students
from ipa.activities.models import Activity
from ipa.assignments import selectors as assignment_selectors
from ipa.assignments.models import Assignment
from ipa.audit import services as audit
from ipa.core.csv_safe import render_csv
from ipa.core.errors import BusinessRuleViolation, Forbidden, NotFound
from ipa.core.ordering import by_text
from ipa.core.permissions import Perm, Scope
from ipa.core.schemas import ERRORS
from ipa.core.security import Principal, principal, requires
from ipa.core.tenancy import require_school_id
from ipa.reports import imports, records
from ipa.scheduling.models import Booking
from ipa.schools.models import School
from ipa.spaces.models import Space

router = Router()
records_router = Router()

MAX_IMPORT_BYTES = 5 * 1024 * 1024

HEADERS = {
    "ca": [
        "Alumne",
        "Correu",
        "IDALU",
        "Grup",
        "Proposta",
        "Àmbit",
        "Estat",
        "Assignada per",
        "Data d'assignació",
        "Inici",
        "Tancament",
        "Sessions fetes",
        "Hores",
    ],
    "es": [
        "Alumno",
        "Correo",
        "IDALU",
        "Grupo",
        "Propuesta",
        "Ámbito",
        "Estado",
        "Asignada por",
        "Fecha de asignación",
        "Inicio",
        "Cierre",
        "Sesiones hechas",
        "Horas",
    ],
    "en": [
        "Student",
        "Email",
        "IDALU",
        "Group",
        "Activity",
        "Area",
        "Status",
        "Assigned by",
        "Assigned on",
        "Started",
        "Closed",
        "Sessions attended",
        "Hours",
    ],
}


def _language(caller: Principal) -> str:
    language = caller.user.preferred_language or "ca"
    return language if language in HEADERS else "ca"


def _school() -> School:
    return School.objects.get(pk=require_school_id())


def _download(content: bytes, content_type: str, filename: str) -> HttpResponse:
    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


class CountByStatus(Schema):
    status: str
    count: int


class DashboardOut(Schema):
    active_users: int
    students: int
    spaces: int
    activities: int
    assignments: int
    upcoming_bookings: int
    attended_sessions: int
    assignments_by_status: list[CountByStatus]
    activities_by_status: list[CountByStatus]


class StudentWithoutAssignmentOut(Schema):
    id: uuid.UUID
    full_name: str
    email: str
    groups: list[str]


@router.get("/dashboard", response={200: DashboardOut, **ERRORS})
@requires(Perm.REPORTS_VIEW_ALL)
def dashboard(request: HttpRequest) -> dict[str, object]:
    def by_status(qs) -> list[dict[str, object]]:  # type: ignore[no-untyped-def]
        return [
            {"status": row["status"], "count": row["n"]}
            for row in qs.values("status").annotate(n=Count("id")).order_by("status")
        ]

    today = timezone.localdate()
    return {
        "active_users": User.objects.filter(status=User.Status.ACTIVE).count(),
        "students": students().exclude(status=User.Status.DEACTIVATED).count(),
        "spaces": Space.objects.count(),
        "activities": Activity.objects.count(),
        "assignments": Assignment.objects.count(),
        "upcoming_bookings": Booking.objects.filter(
            cancelled_at__isnull=True, date__gte=today
        ).count(),
        "attended_sessions": Booking.objects.filter(attended_at__isnull=False).count(),
        "assignments_by_status": by_status(Assignment.objects.all()),
        "activities_by_status": by_status(Activity.objects.all()),
    }


@router.get(
    "/students-without-active-assignment",
    response={200: list[StudentWithoutAssignmentOut], **ERRORS},
)
@requires(Perm.REPORTS_VIEW_ALL)
def students_without_active_assignment(
    request: HttpRequest, group_id: uuid.UUID | None = None
) -> list[dict[str, object]]:
    """Students with no proposal in progress (reference: "alumnes sense IPA")."""
    qs = students().exclude(status=User.Status.DEACTIVATED)
    if group_id:
        qs = qs.filter(group_memberships__group_id=group_id)
    qs = qs.exclude(
        pk__in=Assignment.objects.filter(status__in=Assignment.OPEN_STATUSES).values("student_id")
    ).prefetch_related("group_memberships__group__academic_year")
    return [
        {
            "id": s.id,
            "full_name": s.full_name,
            "email": s.email,
            "groups": [
                m.group.name
                for m in s.group_memberships.all()
                if m.group.academic_year.is_current and m.left_on is None
            ],
        }
        for s in qs.distinct().order_by(by_text("full_name"))[:2000]
    ]


@router.get("/assignments.csv", response={**ERRORS})
@requires(Perm.REPORTS_EXPORT_ALL)
def export_assignments(
    request: HttpRequest,
    academic_year_id: uuid.UUID | None = None,
    group_id: uuid.UUID | None = None,
    status: str | None = None,
) -> HttpResponse:
    caller = principal(request)
    language = _language(caller)
    qs = assignment_selectors.filter_assignments(
        Assignment.objects.all(),
        academic_year_id=academic_year_id,
        group_id=group_id,
        statuses=[s for s in (status or "").split(",") if s],
    )
    qs = assignment_selectors.with_details(qs).order_by(
        by_text("student__full_name"), "assigned_at"
    )
    text = records.labels(language)

    def fmt(value: object) -> str:
        return timezone.localtime(value).strftime("%Y-%m-%d") if value else ""  # type: ignore[arg-type]

    rows = [
        [
            a.student.full_name,
            a.student.email,
            a.student.idalu,
            ", ".join(m.group.name for m in getattr(a.student, "current_memberships", [])),
            a.activity.title,
            a.activity.ambit.name,
            text.get(a.status, a.status),
            a.assigned_by.full_name,
            fmt(a.assigned_at),
            fmt(a.started_at),
            fmt(a.closed_at),
            getattr(a, "class_count", 0),
            round((getattr(a, "minutes", None) or 0) / 60, 2),
        ]
        for a in qs
    ]
    audit.record(
        "report.assignments_exported",
        request=request,
        target_type="report",
        metadata={
            "rows": len(rows),
            "academic_year_id": academic_year_id,
            "group_id": group_id,
            "status": status or "",
        },
    )
    return _download(
        render_csv(HEADERS[language], rows).encode("utf-8"),
        "text/csv; charset=utf-8",
        f"ipa-propostes-{timezone.localdate():%Y-%m-%d}.csv",
    )


# ============================================================================ student records


def _record_student(caller: Principal, student_id: uuid.UUID) -> User:
    scopes = caller.scopes("records.view")
    student = students().filter(pk=student_id).first()
    if student is None:
        raise NotFound("student.not_found")
    if Scope.ALL in scopes or (Scope.OWN in scopes and student.id == caller.user_id):
        return student
    if (
        Scope.GROUP in scopes
        and tutored_student_ids(caller.user_id).filter(student_id=student.id).exists()
    ):
        return student
    if caller.has(Perm.ASSIGNMENTS_VIEW_ALL):
        raise Forbidden("student.out_of_scope", "Only for students of your own group")
    raise NotFound("student.not_found")


def _hide_staff_notes(record: dict[str, object], caller: Principal, student: User) -> None:
    """Staff observations never reach the student."""
    if student.id == caller.user_id and not caller.has(Perm.RECORDS_VIEW_ALL):
        for course in record["by_course"]:  # type: ignore[attr-defined]
            for proposal in course["proposals"]:
                proposal["notes"] = None


class RecordStudentOut(Schema):
    id: uuid.UUID
    full_name: str
    email: str
    idalu: str
    status: str
    group: str | None
    level: str | None
    academic_year: str | None
    tutor: str | None


class AmbitTotalOut(Schema):
    ambit: str
    color: str
    minutes: int
    hours: float
    sessions: int


class RecordSummaryOut(Schema):
    total_minutes: int
    total_hours: float
    attended_sessions: int
    proposals: int
    by_ambit: list[AmbitTotalOut]


class RecordProposalOut(Schema):
    id: uuid.UUID
    title: str
    ambit: str
    ambit_color: str
    is_a_la_carta: bool
    status: str
    course: str
    academic_year: str
    space: str
    assigned_at: dt.date
    started_at: dt.date | None
    closed_at: dt.date | None
    last_session_at: dt.date | None
    sessions: int
    minutes: int
    hours: float
    notes: str | None


class RecordCourseOut(Schema):
    course: str
    proposals: list[RecordProposalOut]


class RecordSessionOut(Schema):
    id: uuid.UUID
    date: dt.date
    ambit: str
    ambit_color: str
    activity: str
    teacher: str
    space: str
    start_time: dt.time | None
    end_time: dt.time | None
    minutes: int
    hours: float
    imported: bool


class StudentRecordOut(Schema):
    student: RecordStudentOut
    summary: RecordSummaryOut
    by_course: list[RecordCourseOut]
    records: list[RecordSessionOut]


RECORD_VIEW = (Perm.RECORDS_VIEW_OWN, Perm.RECORDS_VIEW_GROUP, Perm.RECORDS_VIEW_ALL)


@records_router.get("/students/{uuid:student_id}", response={200: StudentRecordOut, **ERRORS})
@requires(*RECORD_VIEW)
def student_record(request: HttpRequest, student_id: uuid.UUID) -> dict[str, object]:
    caller = principal(request)
    student = _record_student(caller, student_id)
    record = records.student_record(student, language=_language(caller))
    _hide_staff_notes(record, caller, student)
    if student.id != caller.user_id:
        audit.record(
            "student.record_viewed", request=request, target_type="user", target_id=student.id
        )
    return record


@records_router.get("/students/{uuid:student_id}/export", response={**ERRORS})
@requires(*RECORD_VIEW)
def export_student_record(request: HttpRequest, student_id: uuid.UUID, format: str) -> HttpResponse:
    caller = principal(request)
    student = _record_student(caller, student_id)
    if format not in {"pdf", "xlsx", "csv"}:
        raise BusinessRuleViolation("export.invalid_format")
    language = _language(caller)
    record = records.student_record(student, language=language)
    _hide_staff_notes(record, caller, student)
    slug = "".join(c if c.isalnum() else "-" for c in student.full_name.lower()).strip("-")
    audit.record(
        "student.record_exported",
        request=request,
        target_type="user",
        target_id=student.id,
        metadata={"format": format},
    )
    if format == "pdf":
        return _download(
            records.export_pdf(record, language=language, school_name=_school().name),
            "application/pdf",
            f"expedient-{slug}.pdf",
        )
    if format == "xlsx":
        return _download(
            records.export_xlsx(record, language=language),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"expedient-{slug}.xlsx",
        )
    return _download(
        records.export_csv([record], language=language).encode("utf-8"),
        "text/csv; charset=utf-8",
        f"expedient-{slug}.csv",
    )


@records_router.get("/export.csv", response={**ERRORS})
@requires(Perm.REPORTS_EXPORT_ALL)
def export_all_records(request: HttpRequest, group_id: uuid.UUID | None = None) -> HttpResponse:
    caller = principal(request)
    language = _language(caller)
    qs = students()
    if group_id:
        qs = qs.filter(group_memberships__group_id=group_id)
    all_records = [
        records.student_record(s, language=language)
        for s in qs.distinct().order_by(by_text("full_name"))[:3000]
    ]
    audit.record(
        "report.records_exported",
        request=request,
        target_type="report",
        metadata={"students": len(all_records)},
    )
    return _download(
        records.export_csv(all_records, language=language).encode("utf-8"),
        "text/csv; charset=utf-8",
        f"ipa-expedients-{timezone.localdate():%Y-%m-%d}.csv",
    )


class RecordImportRowOut(Schema):
    sheet: str
    line: int
    label: str
    action: str
    status: str
    errors: list[str]


class RecordImportOut(Schema):
    dry_run: bool
    students: int
    sessions: int
    rows: list[RecordImportRowOut]


@records_router.post("/import", response={200: RecordImportOut, **ERRORS})
@requires(Perm.RECORDS_IMPORT_ALL)
def import_records(
    request: HttpRequest,
    file: File[UploadedFile],
    dry_run: Form[bool] = True,
    send_invitations: Form[bool] = False,
) -> dict[str, object]:
    if file.size is None or file.size > MAX_IMPORT_BYTES:
        raise BusinessRuleViolation("import.file_too_large", params={"max_mb": 5})
    return imports.import_records_xlsx(
        file.read(),
        dry_run=dry_run,
        send_invitations=send_invitations,
        actor=principal(request).user,
        school=_school(),
    )
