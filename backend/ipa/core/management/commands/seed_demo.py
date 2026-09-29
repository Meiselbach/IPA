"""Create two fictional demo schools (local development and synthetic evaluation only).

Refuses to run in staging or production. All accounts share ONE randomly generated password
for this run; it is written to backend/.local/demo-credentials.txt (git-ignored) and, in the
local environment, printed once. It is never a fixed, published password.
"""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from config.env import BACKEND_DIR, Environment
from ipa.core.demo import build_demo_school
from ipa.core.owner import owner_alias, owner_mode
from ipa.schools.models import School

DEMO_SCHOOLS = [
    ("institut-demo-nord", "Institut Demo Nord (dades fictícies)", 101),
    ("institut-demo-sud", "Institut Demo Sud (dades fictícies)", 202),
]


class Command(BaseCommand):
    help = "Create two synthetic demo schools with generated identities"

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--replace", action="store_true", help="Delete existing demo schools first"
        )
        parser.add_argument(
            "--credentials-file",
            type=Path,
            default=Path(BACKEND_DIR) / ".local" / "demo-credentials.txt",
            help="Where to write the generated demo password (default: backend/.local/)",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if settings.IPA_ENV not in {Environment.LOCAL, Environment.TEST, Environment.DEMO}:
            raise CommandError("seed_demo only runs in local, test or demo environments")
        password = "Demo-" + secrets.token_urlsafe(12)
        with owner_mode():
            existing = list(School.objects.filter(slug__in=[s for s, _, _ in DEMO_SCHOOLS]))
        if existing and not options["replace"]:
            raise CommandError("Demo schools already exist; use --replace to recreate them")
        for school in existing:
            from django.core.management import call_command

            call_command("delete_school", slug=school.slug, confirm=school.slug)
        summaries = []
        with owner_mode(), transaction.atomic(using=owner_alias()):
            for slug, name, seed in DEMO_SCHOOLS:
                demo = build_demo_school(slug, name, seed=seed, password=password)
                summaries.append(
                    f"{slug}: admin {demo.admin.email}; teacher {demo.teachers[-1].email}; "
                    f"tutor+teacher {demo.tutors[0].email}; student {demo.students[0].email}"
                )
        target: Path = options["credentials_file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            "SYNTHETIC DEMO ACCOUNTS - not for real data\n"
            f"Shared demo password for this run: {password}\n\n" + "\n".join(summaries) + "\n",
            encoding="utf-8",
        )
        self.stdout.write(self.style.SUCCESS("Demo schools created."))
        self.stdout.write("\n".join(summaries))
        self.stdout.write(f"Credentials written to {target} (git-ignored).")
        if settings.IPA_ENV == Environment.LOCAL:
            self.stdout.write(f"Demo password (this run only): {password}")
