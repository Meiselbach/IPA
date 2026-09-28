"""Verify the database-level isolation guarantees (run in CI and after every deployment).

Checks that every table with a ``school_id`` column has Row-Level Security enabled and at
least one policy, that the runtime role cannot bypass RLS, and that Supabase's Data API
roles hold no privileges on application tables. Exit code 1 on any problem.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from ipa.core.owner import owner_alias

GLOBAL_TABLES_WITH_SCHOOL = {"ipa_audit_event"}  # custom policies, checked separately


class Command(BaseCommand):
    help = "Check RLS coverage, role attributes and grants"

    def handle(self, *args: Any, **options: Any) -> None:
        problems: list[str] = []
        with connections[owner_alias()].cursor() as cursor:
            cursor.execute(
                """
                SELECT c.relname, c.relrowsecurity,
                       (SELECT count(*) FROM pg_policies p
                         WHERE p.schemaname = 'public' AND p.tablename = c.relname)
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = 'public'
                JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'school_id'
                WHERE c.relkind = 'r'
                ORDER BY c.relname
                """
            )
            tables = cursor.fetchall()
            for name, rls, policies in tables:
                if not rls:
                    problems.append(f"{name}: row-level security is disabled")
                if policies == 0:
                    problems.append(f"{name}: no RLS policy")
            cursor.execute(
                "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = %s",
                [settings.DB_APP_ROLE],
            )
            row = cursor.fetchone()
            if row is None:
                problems.append(f"runtime role {settings.DB_APP_ROLE} does not exist")
            elif row[0] or row[1]:
                problems.append("runtime role is superuser or can bypass RLS")
            cursor.execute(
                """
                SELECT count(*) FROM pg_tables
                WHERE schemaname = 'public' AND tablename LIKE 'ipa\\_%%' AND tableowner = %s
                """,
                [settings.DB_APP_ROLE],
            )
            owned = cursor.fetchone()
            if owned and owned[0]:
                problems.append("runtime role owns application tables")
            cursor.execute(
                """
                SELECT DISTINCT grantee FROM information_schema.role_table_grants
                WHERE table_schema = 'public' AND table_name LIKE 'ipa\\_%%'
                  AND grantee IN ('anon', 'authenticated', 'PUBLIC')
                """
            )
            problems.extend(
                f"privileges granted to {g} on ipa tables" for (g,) in cursor.fetchall()
            )
        if problems:
            for problem in problems:
                self.stderr.write(f"FAIL {problem}")
            raise CommandError(f"{len(problems)} isolation problem(s) found")
        self.stdout.write(self.style.SUCCESS(f"OK: {len(tables)} school-scoped tables protected"))
