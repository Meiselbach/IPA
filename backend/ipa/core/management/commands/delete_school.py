"""Permanently delete a school and ALL of its data (offboarding / data-deletion requests).

    python manage.py delete_school --slug institut-exemple --confirm institut-exemple

Irreversible. Take and verify a backup first and follow docs/operations/runbooks.md.
A platform-level audit event (without personal data) records the deletion.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction

from ipa.audit.services import record
from ipa.core.owner import owner_alias, owner_mode
from ipa.schools.models import School

# Child tables first. Every table here is filtered by school_id.
TABLES_IN_DELETE_ORDER = [
    "ipa_booking",
    "ipa_slot_override",
    "ipa_space_closure",
    "ipa_student_space_access",
    "ipa_weekly_slot",
    "ipa_assignment_event",
    "ipa_assignment",
    "ipa_notification",
    "ipa_activity",
    "ipa_space_teacher",
    "ipa_space",
    "ipa_group_membership",
    "ipa_group",
    "ipa_term",
    "ipa_academic_year",
    "ipa_account_token",
    "ipa_user_role",
    "ipa_role",
    "ipa_legacy_id_map",
    "ipa_user",
    "ipa_time_slot",
    "ipa_ambit",
]


class Command(BaseCommand):
    help = "Permanently delete a school and all its data"

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--slug", required=True)
        parser.add_argument("--confirm", required=True, help="Repeat the slug to confirm")

    def handle(self, *args: Any, **options: Any) -> None:
        slug = options["slug"]
        if options["confirm"] != slug:
            raise CommandError("Confirmation does not match the slug; nothing deleted")
        alias = owner_alias()
        with owner_mode(), transaction.atomic(using=alias):
            school = School.objects.filter(slug=slug).first()
            if school is None:
                raise CommandError("School not found")
            counts: dict[str, int] = {}
            with connections[alias].cursor() as cursor:
                for table in TABLES_IN_DELETE_ORDER:
                    cursor.execute(f"DELETE FROM {table} WHERE school_id = %s", [school.id])  # noqa: S608 - fixed table names
                    counts[table] = cursor.rowcount
                cursor.execute("SELECT set_config('ipa.audit_purge', 'on', true)")
                cursor.execute("DELETE FROM ipa_audit_event WHERE school_id = %s", [school.id])
                counts["ipa_audit_event"] = cursor.rowcount
                cursor.execute("DELETE FROM ipa_school WHERE id = %s", [school.id])
            record(
                "school.deleted",
                target_type="school",
                target_id=school.id,
                school_id=None,
                metadata={"slug": slug, "rows": sum(counts.values())},
            )
        self.stdout.write(
            self.style.SUCCESS(f"School '{slug}' deleted ({sum(counts.values())} rows).")
        )
