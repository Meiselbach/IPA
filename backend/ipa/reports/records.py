"""Student IPA record ("expedient"): hours per àmbit, proposals per course level, sessions.

Hours count only attended sessions (reference rule). Exports: CSV (formula-safe), XLSX (sheets
Alumnes, Historial, Expedient – the import template) and a presentable PDF.
"""

from __future__ import annotations

import io
import re
import uuid
from collections import defaultdict
from typing import Any

from django.db.models import Prefetch
from django.utils import timezone

from ipa.academics.models import GroupMembership
from ipa.accounts.models import User
from ipa.assignments.models import Assignment
from ipa.core.csv_safe import render_csv, safe_cell
from ipa.scheduling.models import Booking

LABELS: dict[str, dict[str, str]] = {
    "ca": {
        "title": "Historial d'aprenentatge",
        "generated": "Generat",
        "by_ambit": "Dedicació per àmbit",
        "total": "Total",
        "hours": "hores",
        "sessions": "sessions",
        "curriculum": "Expedient per cursos",
        "done": "Sessions realitzades",
        "no_course": "Sense curs",
        "no_room": "Sense aula",
        "imported": "Històric importat",
        "type": "Tipus",
        "proposal": "Proposta",
        "session": "Sessió",
        "student": "Alumne",
        "email": "Correu",
        "idalu": "IDALU",
        "course": "Curs",
        "date": "Data",
        "closed": "Data de tancament",
        "ambit": "Àmbit",
        "activity": "Activitat",
        "status": "Estat",
        "teacher": "Docent",
        "room": "Aula",
        "minutes": "Minuts",
        "hours_col": "Hores",
        "present": "Present",
        "yes": "Sí",
        "notes": "Observacions",
        "year": "Curs acadèmic",
        "group": "Grup",
        "tutor": "Tutor/a",
        "active": "Actiu",
        "withdrawn": "Baixa",
        "start": "Inici",
        "full_name": "Nom complet",
        "IN_PROGRESS": "En curs",
        "COMPLETED": "Finalitzada",
        "INCOMPLETE": "Tancada",
    },
    "es": {
        "title": "Historial de aprendizaje",
        "generated": "Generado",
        "by_ambit": "Dedicación por ámbito",
        "total": "Total",
        "hours": "horas",
        "sessions": "sesiones",
        "curriculum": "Expediente por cursos",
        "done": "Sesiones realizadas",
        "no_course": "Sin curso",
        "no_room": "Sin aula",
        "imported": "Histórico importado",
        "type": "Tipo",
        "proposal": "Propuesta",
        "session": "Sesión",
        "student": "Alumno",
        "email": "Correo",
        "idalu": "IDALU",
        "course": "Curso",
        "date": "Fecha",
        "closed": "Fecha de cierre",
        "ambit": "Ámbito",
        "activity": "Actividad",
        "status": "Estado",
        "teacher": "Docente",
        "room": "Aula",
        "minutes": "Minutos",
        "hours_col": "Horas",
        "present": "Presente",
        "yes": "Sí",
        "notes": "Observaciones",
        "year": "Curso académico",
        "group": "Grupo",
        "tutor": "Tutor/a",
        "active": "Activo",
        "withdrawn": "Baja",
        "start": "Inicio",
        "full_name": "Nombre completo",
        "IN_PROGRESS": "En curso",
        "COMPLETED": "Finalizada",
        "INCOMPLETE": "Cerrada",
    },
    "en": {
        "title": "Learning record",
        "generated": "Generated",
        "by_ambit": "Hours per area",
        "total": "Total",
        "hours": "hours",
        "sessions": "sessions",
        "curriculum": "Record by course",
        "done": "Sessions attended",
        "no_course": "No course",
        "no_room": "No room",
        "imported": "Imported history",
        "type": "Type",
        "proposal": "Activity",
        "session": "Session",
        "student": "Student",
        "email": "Email",
        "idalu": "IDALU",
        "course": "Course",
        "date": "Date",
        "closed": "Closed on",
        "ambit": "Area",
        "activity": "Activity",
        "status": "Status",
        "teacher": "Teacher",
        "room": "Room",
        "minutes": "Minutes",
        "hours_col": "Hours",
        "present": "Present",
        "yes": "Yes",
        "notes": "Notes",
        "year": "School year",
        "group": "Group",
        "tutor": "Tutor",
        "active": "Active",
        "withdrawn": "Withdrawn",
        "start": "Start",
        "full_name": "Full name",
        "IN_PROGRESS": "In progress",
        "COMPLETED": "Finished",
        "INCOMPLETE": "Closed",
    },
}


def labels(language: str | None) -> dict[str, str]:
    return LABELS.get(language or "ca", LABELS["ca"])


def _hours(minutes: int) -> float:
    return round(minutes / 60, 2)


def _level_order(label: str) -> int:
    match = re.match(r"\s*([1-9])", label)
    return int(match.group(1)) if match else 99


def student_record(student: User, *, language: str = "ca") -> dict[str, Any]:
    text = labels(language)
    memberships = list(
        GroupMembership.objects.filter(student=student)
        .select_related("group__academic_year", "group__tutor")
        .order_by("-group__academic_year__start_date")
    )
    level_by_year = {m.group.academic_year_id: (m.group.level or m.group.name) for m in memberships}
    current = next(
        (m for m in memberships if m.group.academic_year.is_current and m.left_on is None), None
    )
    sessions = list(
        Booking.objects.filter(student=student, attended_at__isnull=False)
        .select_related(
            "assignment__activity__ambit",
            "slot__space",
            "slot__teacher",
            "slot__time_slot",
            "attendance_by",
        )
        .order_by("-date")
    )
    records: list[dict[str, Any]] = []
    for b in sessions:
        activity = b.assignment.activity  # type: ignore[union-attr]
        minutes = b.minutes or 0
        records.append(
            {
                "id": b.id,
                "date": b.date,
                "ambit": activity.ambit.name,
                "ambit_color": activity.ambit.color,
                "activity": activity.title,
                "teacher": (b.attendance_by.full_name if b.attendance_by else None)
                or (b.slot.teacher.full_name if b.slot else ""),
                "space": b.slot.space.name if b.slot else text["imported"],
                "start_time": b.slot.time_slot.start_time if b.slot else None,
                "end_time": b.slot.time_slot.end_time if b.slot else None,
                "minutes": minutes,
                "hours": _hours(minutes),
                "imported": b.imported,
            }
        )
    ambit_totals: dict[str, dict[str, Any]] = {}
    for r in records:
        entry = ambit_totals.setdefault(
            r["ambit"],
            {"ambit": r["ambit"], "color": r["ambit_color"], "minutes": 0, "sessions": 0},
        )
        entry["minutes"] += r["minutes"]
        entry["sessions"] += 1
    by_ambit = sorted(
        ({**v, "hours": _hours(v["minutes"])} for v in ambit_totals.values()),
        key=lambda v: -v["minutes"],
    )
    total = sum(r["minutes"] for r in records)

    assignments = list(
        Assignment.objects.filter(student=student)
        .select_related("activity__ambit", "activity__space", "activity__academic_year")
        .prefetch_related(
            Prefetch(
                "bookings",
                queryset=Booking.objects.filter(attended_at__isnull=False),
                to_attr="attended_bookings",
            )
        )
    )
    proposals: list[dict[str, Any]] = []
    for a in assignments:
        attended = getattr(a, "attended_bookings", [])
        minutes = sum(b.minutes or 0 for b in attended)
        dates = sorted(b.date for b in attended)
        course = level_by_year.get(a.activity.academic_year_id) or a.activity.academic_year.name
        proposals.append(
            {
                "id": a.id,
                "title": a.activity.title,
                "ambit": a.activity.ambit.name,
                "ambit_color": a.activity.ambit.color,
                "is_a_la_carta": a.activity.is_a_la_carta,
                "status": a.status,
                "course": course or text["no_course"],
                "academic_year": a.activity.academic_year.name,
                "space": a.activity.space.name if a.activity.space else text["no_room"],
                "assigned_at": timezone.localtime(a.assigned_at).date(),
                "started_at": dates[0]
                if dates
                else (timezone.localtime(a.started_at).date() if a.started_at else None),
                "closed_at": timezone.localtime(a.closed_at).date() if a.closed_at else None,
                "last_session_at": dates[-1] if dates else None,
                "sessions": len(attended),
                "minutes": minutes,
                "hours": _hours(minutes),
                "notes": a.notes,
            }
        )
    proposals.sort(
        key=lambda p: (_level_order(p["course"]), str(p["started_at"] or p["assigned_at"]))
    )
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in proposals:
        grouped[p["course"]].append(p)
    by_course = [
        {"course": course, "proposals": items}
        for course, items in sorted(grouped.items(), key=lambda kv: (_level_order(kv[0]), kv[0]))
    ]
    return {
        "student": {
            "id": student.id,
            "full_name": student.full_name,
            "email": student.email,
            "idalu": student.idalu,
            "status": student.status,
            "group": current.group.name if current else None,
            "level": (current.group.level or None) if current else None,
            "academic_year": current.group.academic_year.name if current else None,
            "tutor": current.group.tutor.full_name if current and current.group.tutor else None,
        },
        "summary": {
            "total_minutes": total,
            "total_hours": _hours(total),
            "attended_sessions": len(records),
            "proposals": len(proposals),
            "by_ambit": by_ambit,
        },
        "by_course": by_course,
        "records": records,
    }


# ---------------------------------------------------------------------- exports


def _csv_rows(record: dict[str, Any], text: dict[str, str]) -> list[list[object]]:
    student = record["student"]
    rows: list[list[object]] = []
    for course in record["by_course"]:
        for p in course["proposals"]:
            rows.append(
                [
                    text["proposal"],
                    student["full_name"],
                    student["idalu"],
                    p["course"],
                    p["started_at"] or p["assigned_at"],
                    p["closed_at"] or "",
                    p["ambit"],
                    p["title"],
                    text.get(p["status"], p["status"]),
                    "",
                    p["space"],
                    p["sessions"],
                    p["minutes"],
                    p["hours"],
                    "",
                    p["notes"] or "",
                ]
            )
    for r in record["records"]:
        rows.append(
            [
                text["session"],
                student["full_name"],
                student["idalu"],
                "",
                r["date"],
                "",
                r["ambit"],
                r["activity"],
                "",
                r["teacher"],
                r["space"],
                1,
                r["minutes"],
                r["hours"],
                text["yes"],
                "",
            ]
        )
    return rows


def csv_header(text: dict[str, str]) -> list[str]:
    return [
        text["type"],
        text["student"],
        text["idalu"],
        text["course"],
        text["date"],
        text["closed"],
        text["ambit"],
        text["activity"],
        text["status"],
        text["teacher"],
        text["room"],
        text["sessions"].capitalize(),
        text["minutes"],
        text["hours_col"],
        text["present"],
        text["notes"],
    ]


def export_csv(records: list[dict[str, Any]], *, language: str) -> str:
    text = labels(language)
    rows: list[list[object]] = []
    for record in records:
        rows.extend(_csv_rows(record, text))
    return render_csv(csv_header(text), rows)


def export_xlsx(record: dict[str, Any], *, language: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    text = labels(language)
    workbook = Workbook()
    students_sheet = workbook.create_sheet("Alumnes", 0)
    workbook.remove(workbook.worksheets[1])  # the default empty sheet
    student = record["student"]
    students_sheet.append(
        [
            text["full_name"],
            text["email"],
            text["idalu"],
            text["year"],
            text["group"],
            text["tutor"],
            text["status"],
        ]
    )
    students_sheet.append(
        [
            safe_cell(student["full_name"]),
            safe_cell(student["email"]),
            safe_cell(student["idalu"]),
            safe_cell(student["academic_year"] or ""),
            safe_cell(student["group"] or ""),
            safe_cell(student["tutor"] or ""),
            text["withdrawn"] if student["status"] == User.Status.DEACTIVATED else text["active"],
        ]
    )
    history = workbook.create_sheet("Historial")
    history.append(
        [
            text["date"],
            text["ambit"],
            text["activity"],
            text["teacher"],
            text["room"],
            text["minutes"],
            text["present"],
        ]
    )
    for r in record["records"]:
        history.append(
            [
                r["date"],
                safe_cell(r["ambit"]),
                safe_cell(r["activity"]),
                safe_cell(r["teacher"]),
                safe_cell(r["space"]),
                r["minutes"],
                text["yes"],
            ]
        )
    curriculum = workbook.create_sheet("Expedient")
    curriculum.append(
        [
            text["course"],
            text["proposal"],
            text["ambit"],
            text["status"],
            text["start"],
            text["closed"],
            text["room"],
            text["sessions"].capitalize(),
            text["hours_col"],
            text["notes"],
        ]
    )
    for course in record["by_course"]:
        for p in course["proposals"]:
            curriculum.append(
                [
                    safe_cell(p["course"]),
                    safe_cell(p["title"]),
                    safe_cell(p["ambit"]),
                    text.get(p["status"], p["status"]),
                    p["started_at"],
                    p["closed_at"],
                    safe_cell(p["space"]),
                    p["sessions"],
                    p["hours"],
                    safe_cell(p["notes"] or ""),
                ]
            )
    header_fill = PatternFill("solid", fgColor="1F2937")
    for sheet in workbook.worksheets:
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for index, column in enumerate(sheet.iter_cols(values_only=True), start=1):
            width = max(len(str(value or "")) for value in column) + 2
            sheet.column_dimensions[get_column_letter(index)].width = min(max(width, 10), 48)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _pdf_text(value: object) -> str:
    """Core PDF fonts are Latin-1: map the few typographic characters outside it."""
    replacements = {
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "—": "-",
        "–": "-",
        "·": "·",
        "…": "...",
    }
    text = str(value)
    for source, target in replacements.items():
        text = text.replace(source, target)
    return text.encode("latin-1", "replace").decode("latin-1")


def export_pdf(  # noqa: PLR0915 - linear page layout
    record: dict[str, Any], *, language: str, school_name: str
) -> bytes:
    from fpdf import FPDF

    text = labels(language)
    student = record["student"]
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.set_title(_pdf_text(f"{text['title']} - {student['full_name']}"))
    pdf.set_author(_pdf_text(school_name))
    pdf.add_page()
    # Header band (brand colours of the app).
    pdf.set_fill_color(31, 41, 55)
    pdf.rect(0, 0, 210, 38, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_xy(14, 10)
    pdf.cell(0, 5, _pdf_text(school_name.upper()))
    pdf.set_font("Helvetica", "B", 20)
    pdf.set_xy(14, 17)
    pdf.cell(0, 10, _pdf_text(text["title"]))
    pdf.set_text_color(31, 41, 55)
    pdf.set_xy(14, 46)
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 8, _pdf_text(student["full_name"]), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(95, 107, 118)
    details = " · ".join(
        str(v)
        for v in [
            f"IDALU {student['idalu']}" if student["idalu"] else None,
            student["level"] or student["group"],
            student["academic_year"],
            f"{text['generated']}: {timezone.localdate():%d/%m/%Y}",
        ]
        if v
    )
    pdf.set_x(14)
    pdf.cell(0, 6, _pdf_text(details), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    def heading(label: str) -> None:
        pdf.set_x(14)
        pdf.set_text_color(31, 41, 55)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, _pdf_text(label), new_x="LMARGIN", new_y="NEXT")

    heading(text["by_ambit"])
    summary = record["summary"]
    total = summary["total_minutes"] or 1
    for item in summary["by_ambit"]:
        color = item["color"].lstrip("#")
        rgb = tuple(int(color[i : i + 2], 16) for i in (0, 2, 4))
        pdf.set_x(14)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(38, 55, 70)
        pdf.cell(60, 6, _pdf_text(item["ambit"]))
        width = 90 * item["minutes"] / total
        y = pdf.get_y() + 1.5
        pdf.set_fill_color(229, 231, 235)
        pdf.rect(76, y, 90, 3, style="F")
        pdf.set_fill_color(*rgb)
        pdf.rect(76, y, max(width, 0.5), 3, style="F")
        pdf.set_x(170)
        pdf.cell(
            0,
            6,
            _pdf_text(f"{item['hours']:.1f} h · {item['sessions']}"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
    pdf.set_x(14)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(
        0,
        8,
        _pdf_text(
            f"{text['total']}: {summary['total_hours']:.1f} {text['hours']} · "
            f"{summary['attended_sessions']} {text['sessions']}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(3)
    heading(text["curriculum"])
    for course in record["by_course"]:
        pdf.set_x(14)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(62, 161, 140)
        pdf.cell(0, 7, _pdf_text(course["course"]), new_x="LMARGIN", new_y="NEXT")
        for p in course["proposals"]:
            pdf.set_x(18)
            pdf.set_text_color(38, 55, 70)
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(0, 5, _pdf_text(p["title"]), new_x="LMARGIN", new_y="NEXT")
            pdf.set_x(18)
            pdf.set_font("Helvetica", "", 8)
            pdf.set_text_color(95, 107, 118)
            dates = f"{p['started_at'] or p['assigned_at']:%d/%m/%Y}" + (
                f" - {p['closed_at']:%d/%m/%Y}" if p["closed_at"] else ""
            )
            pdf.cell(
                0,
                5,
                _pdf_text(
                    f"{p['ambit']} · {text.get(p['status'], p['status'])} · {dates} · "
                    f"{p['sessions']} {text['sessions']} · {p['hours']:.1f} h"
                ),
                new_x="LMARGIN",
                new_y="NEXT",
            )
        pdf.ln(1)
    pdf.ln(2)
    heading(text["done"])
    pdf.set_font("Helvetica", "", 8)
    for r in record["records"]:
        pdf.set_x(14)
        pdf.set_text_color(38, 55, 70)
        pdf.cell(22, 5, _pdf_text(f"{r['date']:%d/%m/%Y}"))
        pdf.cell(110, 5, _pdf_text(f"{r['activity']} · {r['ambit']}"[:80]))
        pdf.set_text_color(95, 107, 118)
        pdf.cell(
            0,
            5,
            _pdf_text(f"{r['space']} · {r['hours']:.1f} h"[:40]),
            new_x="LMARGIN",
            new_y="NEXT",
        )
    return bytes(pdf.output())


def record_for(student_id: uuid.UUID, *, language: str) -> dict[str, Any] | None:
    student = User.objects.filter(pk=student_id).first()
    return student_record(student, language=language) if student else None
