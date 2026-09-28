"""`migrate` that defaults to the owner connection (``migrator`` alias) when configured.

The runtime role cannot create or alter tables, so migrations must run with the owner
role (ADR 0003). Tests and single-role local setups keep using ``default``.
"""

from typing import Any

from django.conf import settings
from django.core.management.commands.migrate import Command as DjangoMigrate


class Command(DjangoMigrate):
    def handle(self, *args: Any, **options: Any) -> None:
        if options.get("database") == "default" and "migrator" in settings.DATABASES:
            options["database"] = "migrator"
        super().handle(*args, **options)
