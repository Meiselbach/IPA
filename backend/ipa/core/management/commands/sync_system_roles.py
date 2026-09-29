"""Refresh the system roles of every school from the templates in ipa/core/permissions.py.

Run after changing ROLE_TEMPLATES (custom roles are never touched):

    python manage.py sync_system_roles
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction

from ipa.accounts.services import seed_system_roles
from ipa.core.owner import owner_alias, owner_mode
from ipa.core.tenancy import school_context
from ipa.schools.models import School


class Command(BaseCommand):
    help = "Update system roles of all schools from the code templates"

    def handle(self, *args: Any, **options: Any) -> None:
        with owner_mode(), transaction.atomic(using=owner_alias()):
            schools = list(School.objects.all())
            for school in schools:
                with school_context(school.id):
                    seed_system_roles()
        self.stdout.write(
            self.style.SUCCESS(f"System roles synchronised for {len(schools)} school(s).")
        )
