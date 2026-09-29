"""Import of the XLSX record template (sheets "Alumnes"/"Alumnos" and "Historial").

All-or-nothing with a dry-run preview (same contract as the CSV roster import):

* **Alumnes** – ``Nom complet`` (Nombre completo / Full name), ``Email`` (Correu), ``IDALU``,
  ``Grup`` (Grupo, a group of the current year), ``Estat`` (Estado: Actiu/Baixa). Existing
  students are matched by email, then IDALU, and updated; new ones are invited (no
  password is ever set by an import).
* **Historial** – ``Email`` or ``IDALU`` or ``Alumne`` (full name), ``Data`` (Fecha),
  ``Activitat`` (Actividad), ``Àmbit`` (Ámbito), ``Minuts`` (Minutos). Each row becomes an
  imported attended session; the proposal is created as finished if it does not exist.
"""

from __future__ import annotations

import datetime as dt
import io
import unicodedata
from typing import Any

from django.db import transaction
from django.utils import timezone

from ipa.academics.models import AcademicYear, Group, GroupMembership
from ipa.accounts.models import Role, User, UserManager
from ipa.accounts.selectors import students
from ipa.activities.models import Activity
from ipa.assignments.models import Assignment, AssignmentEvent
from ipa.audit import services as audit
from ipa.core.errors import BusinessRuleViolation
from ipa.core.permissions import RoleTemplate
from ipa.core.validators import normalize_email_address
from ipa.scheduling.models import Booking
from ipa.schools.models import Ambit, School

MAX_ROWS = 5000
MAX_MINUTES = 600

_STUDENT_COLUMNS = {
    "nom complet": "full_name",
    "nombre completo": "full_name",
    "full name": "full_name",
    "nom": "full_name",
    "nombre": "full_name",
    "email": "email",
    "correu": "email",
    "correo": "email",
    "idalu": "idalu",
    "grup": "group",
    "grupo": "group",
    "group": "group",
    "estat": "status",
    "estado": "status",
    "status": "status",
}
_HISTORY_COLUMNS = {
    "email": "email",
    "correu": "email",
    "correo": "email",
    "idalu": "idalu",
    "alumne": "student",
    "alumno": "student",
    "student": "student",
    "nom complet": "student",
    "nombre completo": "student",
    "data": "date",
    "fecha": "date",
    "date": "date",
    "activitat": "activity",
    "actividad": "activity",
    "activity": "activity",
    "àmbit": "ambit",
    "ambit": "ambit",
    "ámbito": "ambit",
    "ambito": "ambit",
    "minuts": "minutes",
    "minutos": "minutes",
    "minutes": "minutes",
}
_WITHDRAWN = {"baixa", "baja", "withdrawn", "inactive", "inactiu", "inactivo"}


def _key(value: object) -> str:
    return unicodedata.normalize("NFC", str(value or "")).strip().lower()


def _sheet_rows(
    workbook: Any, names: tuple[str, ...], columns: dict[str, str]
) -> list[dict[str, Any]]:
    sheet = next((workbook[n] for n in workbook.sheetnames if _key(n) in names), None)
    if sheet is None:
        return []
    rows = sheet.iter_rows(values_only=True)
    header = next(rows, None)
    if header is None:
        return []
    mapping = [columns.get(_key(h), "") for h in header]
    result = []
    for values in rows:
        if values is None or all(v in (None, "") for v in values):
            continue
        result.append(
            {mapping[i]: v for i, v in enumerate(values) if i < len(mapping) and mapping[i]}
        )
        if len(result) > MAX_ROWS:
            raise BusinessRuleViolation("import.too_many_rows", params={"max": MAX_ROWS})
    return result


def _parse_date(value: object) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    text = str(value or "").strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def import_records_xlsx(  # noqa: PLR0912, PLR0915 - one validation pass per sheet
    data: bytes, *, dry_run: bool, send_invitations: bool, actor: User, school: School
) -> dict[str, object]:
    from openpyxl import load_workbook

    from ipa.academics.services import add_students_to_group
    from ipa.accounts.services import invite_user

    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise BusinessRuleViolation("import.invalid_file", "Not a valid XLSX file") from None
    student_rows = _sheet_rows(workbook, ("alumnes", "alumnos", "students"), _STUDENT_COLUMNS)
    history_rows = _sheet_rows(workbook, ("historial", "history"), _HISTORY_COLUMNS)
    workbook.close()
    if not student_rows and not history_rows:
        raise BusinessRuleViolation("import.missing_sheets")

    year = AcademicYear.objects.filter(is_current=True).first()
    groups = {g.name.lower(): g for g in Group.objects.filter(academic_year=year)} if year else {}
    by_email = {u.email: u for u in students()}
    by_idalu = {u.idalu: u for u in by_email.values() if u.idalu}
    taken_emails = set(User.objects.values_list("email", flat=True))
    results: list[dict[str, object]] = []
    planned_students: dict[str, dict[str, Any]] = {}

    for line, row in enumerate(student_rows, start=2):
        errors: list[str] = []
        name = str(row.get("full_name") or "").strip()
        idalu = str(row.get("idalu") or "").strip()
        raw_email = str(row.get("email") or "").strip()
        email = ""
        if raw_email:
            try:
                email = normalize_email_address(UserManager.normalize_email(raw_email))
            except ValueError:
                errors.append("email.invalid")
        existing = by_email.get(email) if email else None
        existing = existing or (by_idalu.get(idalu) if idalu else None)
        if not 2 <= len(name) <= 200:
            errors.append("full_name.invalid")
        if existing is None:
            if not raw_email:
                errors.append("email.required")
            elif email in taken_emails:
                errors.append("email.exists")
        group_name = str(row.get("group") or "").strip()
        if group_name and group_name.lower() not in groups:
            errors.append("group.unknown")
        withdrawn = _key(row.get("status")) in _WITHDRAWN
        planned_students[email or idalu] = {"existing": existing}
        results.append(
            {
                "sheet": "Alumnes",
                "line": line,
                "label": name,
                "action": "update" if existing else "create",
                "status": "error" if errors else "ok",
                "errors": errors,
                "_data": {
                    "existing": existing,
                    "email": email,
                    "name": name,
                    "idalu": idalu,
                    "group": group_name,
                    "withdrawn": withdrawn,
                },
            }
        )

    by_name: dict[str, list[User]] = {}
    for user in by_email.values():
        by_name.setdefault(user.full_name.lower(), []).append(user)
    ambits = {a.name.lower(): a for a in Ambit.objects.all()}
    for line, row in enumerate(history_rows, start=2):
        errors = []
        email = _key(row.get("email"))
        idalu = str(row.get("idalu") or "").strip()
        name = str(row.get("student") or "").strip()
        student: User | None = by_email.get(email) or (by_idalu.get(idalu) if idalu else None)
        pending = email in planned_students or (idalu and idalu in planned_students)
        if student is None and name:
            matches = by_name.get(name.lower(), [])
            if len(matches) == 1:
                student = matches[0]
            elif len(matches) > 1:
                errors.append("student.ambiguous")
        if student is None and not pending and "student.ambiguous" not in errors:
            errors.append("student.not_found")
        date = _parse_date(row.get("date"))
        if date is None:
            errors.append("date.invalid")
        title = str(row.get("activity") or "").strip()
        if not 2 <= len(title) <= 160:
            errors.append("activity.invalid")
        try:
            minutes = int(float(str(row.get("minutes") or 0).replace(",", ".")))
        except ValueError:
            minutes = 0
        if not 0 < minutes <= MAX_MINUTES:
            errors.append("minutes.invalid")
        ambit_name = str(row.get("ambit") or "General").strip()[:100] or "General"
        results.append(
            {
                "sheet": "Historial",
                "line": line,
                "label": f"{name or email or idalu} · {title}",
                "action": "create",
                "status": "error" if errors else "ok",
                "errors": errors,
                "_data": {
                    "student": student,
                    "email": email,
                    "idalu": idalu,
                    "date": date,
                    "title": title,
                    "minutes": minutes,
                    "ambit": ambit_name,
                },
            }
        )

    has_errors = any(r["errors"] for r in results)
    if not dry_run and not has_errors:
        if year is None and history_rows:
            raise BusinessRuleViolation("import.no_current_year")
        with transaction.atomic():
            _apply(
                results,
                actor=actor,
                school=school,
                groups=groups,
                year=year,
                ambits=ambits,
                send_invitations=send_invitations,
                invite_user=invite_user,
                add_students_to_group=add_students_to_group,
            )
        audit.record(
            "records.imported",
            actor_id=actor.id,
            target_type="import",
            metadata={
                "students": sum(1 for r in results if r["sheet"] == "Alumnes"),
                "sessions": sum(1 for r in results if r["sheet"] == "Historial"),
            },
        )
    for r in results:
        r.pop("_data", None)
        if not dry_run and not has_errors:
            r["status"] = "imported"
    return {
        "dry_run": dry_run or has_errors,
        "students": sum(1 for r in results if r["sheet"] == "Alumnes"),
        "sessions": sum(1 for r in results if r["sheet"] == "Historial"),
        "rows": results,
    }


def _apply(  # noqa: PLR0912 - one branch per template column
    results: list[dict[str, Any]],
    *,
    actor: User,
    school: School,
    groups: dict[str, Group],
    year: AcademicYear | None,
    ambits: dict[str, Ambit],
    send_invitations: bool,
    invite_user: Any,
    add_students_to_group: Any,
) -> None:
    student_role = Role.objects.get(code=RoleTemplate.STUDENT.value)
    resolved: dict[str, User] = {}
    for r in (x for x in results if x["sheet"] == "Alumnes"):
        data = r["_data"]
        user = data["existing"]
        if user is None:
            user = invite_user(
                actor=actor,
                school=school,
                email=data["email"],
                full_name=data["name"],
                role_ids=[student_role.id],
                send_email=send_invitations,
            )
        else:
            user.full_name = data["name"]
        if data["idalu"]:
            user.idalu = data["idalu"]
        if data["withdrawn"] and user.status != User.Status.DEACTIVATED:
            user.status = User.Status.DEACTIVATED
            user.deactivated_at = timezone.now()
        user.save()
        if data["group"]:
            group = groups[data["group"].lower()]
            if not GroupMembership.objects.filter(
                group=group, student=user, left_on__isnull=True
            ).exists():
                add_students_to_group(group.id, [user.id], actor=actor)
        for key in (data["email"], data["idalu"]):
            if key:
                resolved[key] = user
    for r in (x for x in results if x["sheet"] == "Historial"):
        data = r["_data"]
        student = data["student"] or resolved.get(data["email"]) or resolved.get(data["idalu"])
        assert student is not None  # noqa: S101 - validated above
        assert year is not None  # noqa: S101 - validated above
        ambit = ambits.get(data["ambit"].lower())
        if ambit is None:
            ambit = Ambit.objects.create(name=data["ambit"], position=len(ambits) + 1)
            ambits[ambit.name.lower()] = ambit
        activity = Activity.objects.filter(title=data["title"], ambit=ambit).first()
        if activity is None:
            activity = Activity.objects.create(
                title=data["title"],
                ambit=ambit,
                academic_year=year,
                created_by=actor,
                status=Activity.Status.COMPLETED,
                completed_at=timezone.now(),
            )
        assignment = Assignment.objects.filter(student=student, activity=activity).first()
        closed_at = timezone.make_aware(dt.datetime.combine(data["date"], dt.time(12)))
        if assignment is None:
            assignment = Assignment.objects.create(
                student=student,
                activity=activity,
                assigned_by=actor,
                status=Assignment.Status.COMPLETED,
                assigned_at=closed_at,
                started_at=closed_at,
                closed_at=closed_at,
                closed_by=actor,
            )
            AssignmentEvent.objects.create(
                assignment=assignment,
                to_status=Assignment.Status.COMPLETED,
                actor=actor,
                reason=AssignmentEvent.Reason.IMPORTED,
            )
        Booking.objects.create(
            student=student,
            date=data["date"],
            assignment=assignment,
            booked_by=actor,
            attended_at=closed_at,
            attendance_by=actor,
            minutes=data["minutes"],
            imported=True,
        )
