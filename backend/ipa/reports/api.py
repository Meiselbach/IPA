from __future__ import annotations

import uuid

from django.db.models import Count
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from ninja import Router, Schema

from ipa.academics.selectors import tutored_student_ids
from ipa.accounts.models import User
from ipa.accounts.selectors import students
from ipa.activities.models import Activity
from ipa.assignments import selectors as assignment_selectors
from ipa.assignments.models import Assignment, Enrollment
from ipa.audit import services as audit
from ipa.core.csv_safe import render_csv
from ipa.core.ordering import by_text
from ipa.core.permissions import Perm, Scope
from ipa.core.schemas import ERRORS
from ipa.core.security import principal, requires
from ipa.spaces.models import Space

router = Router()

WEEKDAYS = {
    "ca": ["Dl", "Dt", "Dc", "Dj", "Dv", "Ds", "Dg"],
    "es": ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"],
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
}
HEADERS = {
    "ca": [
        "Alumne",
        "Correu",
        "Grup",
        "Proposta",
        "Àmbit",
        "Estat",
        "Assignada per",
        "Data d'assignació",
        "Inici",
        "Tancament",
        "Horari",
        "Classes fetes",
    ],
    "es": [
        "Alumno",
        "Correo",
        "Grupo",
        "Propuesta",
        "Ámbito",
        "Estado",
        "Asignada por",
        "Fecha de asignación",
        "Inicio",
        "Cierre",
        "Horario",
        "Clases hechas",
    ],
    "en": [
        "Student",
        "Email",
        "Group",
        "Activity",
        "Area",
        "Status",
        "Assigned by",
        "Assigned on",
        "Started",
        "Closed",
        "Timetable",
        "Classes attended",
    ],
}


class CountByStatus(Schema):
    status: str
    count: int


class DashboardOut(Schema):
    active_users: int
    students: int
    spaces: int
    activities: int
    assignments: int
    active_placements: int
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

    return {
        "active_users": User.objects.filter(status=User.Status.ACTIVE).count(),
        "students": students().exclude(status=User.Status.DEACTIVATED).count(),
        "spaces": Space.objects.count(),
        "activities": Activity.objects.count(),
        "assignments": Assignment.objects.count(),
        "active_placements": Enrollment.objects.filter(removed_at__isnull=True).count(),
        "assignments_by_status": by_status(Assignment.objects.all()),
        "activities_by_status": by_status(Activity.objects.all()),
    }


@router.get(
    "/students-without-active-assignment",
    response={200: list[StudentWithoutAssignmentOut], **ERRORS},
)
@requires(Perm.REPORTS_VIEW_GROUP, Perm.REPORTS_VIEW_ALL)
def students_without_active_assignment(
    request: HttpRequest, group_id: uuid.UUID | None = None
) -> list[dict[str, object]]:
    """Students with no ASSIGNED/IN_PROGRESS assignment (reference: "without IPA")."""
    caller = principal(request)
    qs = students().exclude(status=User.Status.DEACTIVATED)
    if Scope.ALL not in caller.scopes("reports.view"):
        qs = qs.filter(pk__in=tutored_student_ids(caller.user_id))
    if group_id:
        qs = qs.filter(group_memberships__group_id=group_id)
    qs = qs.exclude(
        pk__in=Assignment.objects.filter(status__in=Assignment.OPEN_STATUSES).values("student_id")
    ).prefetch_related("group_memberships__group")
    return [
        {
            "id": s.id,
            "full_name": s.full_name,
            "email": s.email,
            "groups": [
                m.group.name
                for m in s.group_memberships.all()
                if m.group.academic_year_id is not None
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
    language = caller.user.preferred_language or "ca"
    if language not in HEADERS:
        language = "ca"
    days = WEEKDAYS[language]
    qs = assignment_selectors.filter_assignments(
        Assignment.objects.all(),
        academic_year_id=academic_year_id,
        group_id=group_id,
        statuses=[s for s in (status or "").split(",") if s],
    )
    qs = assignment_selectors.with_details(qs).order_by(
        by_text("student__full_name"), "assigned_at"
    )

    def fmt(value: object) -> str:
        return timezone.localtime(value).strftime("%Y-%m-%d") if value else ""  # type: ignore[arg-type]

    rows = []
    for a in qs:
        placements = " | ".join(
            f"{days[p.weekday]} {p.time_slot.start_time:%H:%M}-{p.time_slot.end_time:%H:%M}"
            + (f" {p.session.space.name}" if p.session.space else "")
            for p in getattr(a, "active_enrollments", [])
        )
        rows.append(
            [
                a.student.full_name,
                a.student.email,
                ", ".join(m.group.name for m in getattr(a.student, "current_memberships", [])),
                a.activity.title,
                a.activity.ambit.name,
                a.status,
                a.assigned_by.full_name,
                fmt(a.assigned_at),
                fmt(a.started_at),
                fmt(a.closed_at),
                placements,
                getattr(a, "class_count", 0),
            ]
        )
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
    response = HttpResponse(
        render_csv(HEADERS[language], rows), content_type="text/csv; charset=utf-8"
    )
    filename = f"ipa-assignments-{timezone.localdate():%Y-%m-%d}.csv"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
