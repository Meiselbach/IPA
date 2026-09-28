"""Create a school (tenant) and optionally invite its first administrator.

    python manage.py create_school --slug institut-exemple --name "Institut Exemple" \
        --admin-email direccio@example.cat --admin-name "Nom Cognom"

Runs with the owner role (owner mode). The administrator receives an activation email and
chooses their own password; no password is ever printed or stored by this command.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ipa.accounts.models import Role
from ipa.accounts.services import invite_user
from ipa.core.owner import owner_alias, owner_mode
from ipa.core.permissions import RoleTemplate
from ipa.core.tenancy import school_context
from ipa.schools.models import School
from ipa.schools.services import create_school


class Command(BaseCommand):
    help = "Create a school with default settings and roles; optionally invite an admin."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--slug", required=True)
        parser.add_argument("--name", required=True)
        parser.add_argument("--admin-email")
        parser.add_argument("--admin-name")
        parser.add_argument(
            "--no-defaults",
            action="store_true",
            help="Do not create the default time slot and àmbits",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if bool(options["admin_email"]) != bool(options["admin_name"]):
            raise CommandError("--admin-email and --admin-name must be given together")
        with owner_mode(), transaction.atomic(using=owner_alias()):
            if School.objects.filter(slug=options["slug"]).exists():
                raise CommandError("A school with this slug already exists")
            school = create_school(
                slug=options["slug"],
                name=options["name"],
                with_defaults=not options["no_defaults"],
            )
            if options["admin_email"]:
                with school_context(school.id):
                    admin_role = Role.objects.get(code=RoleTemplate.SCHOOL_ADMIN.value)
                    invite_user(
                        actor=None,
                        school=school,
                        email=options["admin_email"],
                        full_name=options["admin_name"],
                        role_ids=[admin_role.id],
                    )
        self.stdout.write(self.style.SUCCESS(f"School '{school.slug}' created ({school.id})."))
        if options["admin_email"]:
            self.stdout.write("An activation email was sent to the administrator.")
