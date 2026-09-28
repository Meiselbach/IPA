"""Bulk user import from CSV (roster import). All-or-nothing, with a dry-run preview.

Accepted headers (case-insensitive, Catalan aliases in brackets):
``email`` (correu), ``full_name`` (nom), ``role`` (rol), ``group`` (grup, optional; a group of
the current academic year). Separator: comma or semicolon.
"""

from __future__ import annotations

import csv
import io

from django.db import transaction
from email_validator import EmailNotValidError, validate_email

from ipa.academics.models import Group
from ipa.accounts.models import Role, User, UserManager
from ipa.audit import services as audit
from ipa.core.errors import BusinessRuleViolation
from ipa.core.permissions import RoleTemplate
from ipa.schools.models import School

MAX_ROWS = 2000
_ALIASES = {
    "email": "email",
    "correu": "email",
    "correo": "email",
    "full_name": "full_name",
    "nom": "full_name",
    "nombre": "full_name",
    "name": "full_name",
    "role": "role",
    "rol": "role",
    "group": "group",
    "grup": "group",
    "grupo": "group",
}


def _read(text: str) -> list[dict[str, str]]:
    sample = text[:2048]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")), delimiter=delimiter)
    if reader.fieldnames is None:
        raise BusinessRuleViolation("import.empty")
    mapping = {name: _ALIASES.get(name.strip().lower(), "") for name in reader.fieldnames}
    if not {"email", "full_name", "role"} <= set(mapping.values()):
        raise BusinessRuleViolation(
            "import.missing_columns", params={"required": ["email", "full_name", "role"]}
        )
    rows: list[dict[str, str]] = []
    for raw in reader:
        rows.append({mapping[k]: (v or "").strip() for k, v in raw.items() if k and mapping.get(k)})
        if len(rows) > MAX_ROWS:
            raise BusinessRuleViolation("import.too_many_rows", params={"max": MAX_ROWS})
    return rows


def import_users_csv(
    text: str, *, dry_run: bool, send_invitations: bool, actor: User, school: School
) -> dict[str, object]:
    from ipa.academics.services import add_students_to_group
    from ipa.accounts.services import invite_user

    rows = _read(text)
    roles = {r.code: r for r in Role.objects.all()}
    groups = {g.name.lower(): g for g in Group.objects.filter(academic_year__is_current=True)}
    existing = set(User.objects.values_list("email", flat=True))
    seen: set[str] = set()
    results: list[dict[str, object]] = []

    for index, row in enumerate(rows, start=2):  # line 1 is the header
        errors: list[str] = []
        email = UserManager.normalize_email(row.get("email", ""))
        try:
            validate_email(email, check_deliverability=False)
        except EmailNotValidError:
            errors.append("email.invalid")
        if email in existing:
            errors.append("email.exists")
        if email in seen:
            errors.append("email.duplicate_in_file")
        seen.add(email)
        name = row.get("full_name", "")
        if not 2 <= len(name) <= 200:
            errors.append("full_name.invalid")
        role_code = row.get("role", "").upper()
        if role_code not in roles:
            errors.append("role.unknown")
        group_name = row.get("group", "")
        if group_name:
            if group_name.lower() not in groups:
                errors.append("group.unknown")
            elif role_code != RoleTemplate.STUDENT.value:
                errors.append("group.only_students")
        results.append(
            {
                "line": index,
                "email": email,
                "full_name": name,
                "role": role_code,
                "group": group_name,
                "status": "error" if errors else "ok",
                "errors": errors,
            }
        )

    has_errors = any(r["errors"] for r in results)
    created = 0
    if not dry_run and not has_errors:
        with transaction.atomic():
            for result in results:
                user = invite_user(
                    actor=actor,
                    school=school,
                    email=str(result["email"]),
                    full_name=str(result["full_name"]),
                    role_ids=[roles[str(result["role"])].id],
                    send_email=send_invitations,
                )
                if result["group"]:
                    group = groups[str(result["group"]).lower()]
                    add_students_to_group(group.id, [user.id], actor=actor)
                result["status"] = "created"
                created += 1
        audit.record(
            "user.imported", actor_id=actor.id, target_type="user", metadata={"count": created}
        )
    return {"dry_run": dry_run or has_errors, "created": created, "rows": results}
