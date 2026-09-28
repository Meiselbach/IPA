"""Least-privilege grants for the runtime role (ADR 0003).

Applied after every ``migrate`` (post_migrate signal) by the owner role, so new tables are
covered automatically. Idempotent.
"""

from __future__ import annotations

import logging
from typing import Any

from django.conf import settings
from django.db import connections

logger = logging.getLogger(__name__)

SCHOOL_UPDATABLE_COLUMNS = (
    "name",
    "timezone",
    "default_language",
    "teaching_weekdays",
    "enforce_capacity",
    "primary_color",
    "updated_at",
)


def _quote(identifier: str) -> str:
    if not identifier.replace("_", "").isalnum():
        raise ValueError("Invalid identifier")
    return f'"{identifier}"'


def apply_grants(using: str = "default") -> bool:
    role = settings.DB_APP_ROLE
    connection = connections[using]
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role])
        if cursor.fetchone() is None:
            logger.warning("Application role does not exist; grants skipped")
            return False
        cursor.execute("SELECT current_user")
        row = cursor.fetchone()
        if row is not None and row[0] == role:
            return False  # running as the app role itself: nothing to grant
        app = _quote(role)
        statements = [
            f"GRANT USAGE ON SCHEMA public TO {app}",
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {app}",
            f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {app}",
            # Migration bookkeeping: read-only (readiness check).
            f"REVOKE INSERT, UPDATE, DELETE ON django_migrations FROM {app}",
            # Schools: created/deleted only by platform commands; limited updatable columns.
            f"REVOKE INSERT, UPDATE, DELETE ON ipa_school FROM {app}",
            f"GRANT UPDATE ({', '.join(SCHOOL_UPDATABLE_COLUMNS)}) ON ipa_school TO {app}",
            # Audit trail: append-only for the application.
            f"REVOKE UPDATE, DELETE, TRUNCATE ON ipa_audit_event FROM {app}",
            # Legacy id map: only written by the import tool (owner role).
            f"REVOKE INSERT, UPDATE, DELETE ON ipa_legacy_id_map FROM {app}",
            f"REVOKE TRUNCATE ON ALL TABLES IN SCHEMA public FROM {app}",
        ]
        # Supabase exposes the public schema through its Data API roles; make sure they
        # hold nothing on our tables (defence in depth, see docs/operations/supabase-setup.md).
        for api_role in ("anon", "authenticated"):
            cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [api_role])
            if cursor.fetchone() is not None:
                statements.append(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {api_role}")
        for statement in statements:
            cursor.execute(statement)
    logger.info("Least-privilege grants applied")
    return True


def on_post_migrate(sender: Any, using: str = "default", **kwargs: Any) -> None:
    # Only once per migrate run (the signal fires for every app).
    if getattr(sender, "label", None) != "core":
        return
    apply_grants(using=using)


class UnsafeDatabaseRole(RuntimeError):
    pass


def verify_runtime_role(using: str = "default") -> list[str]:
    """Return problems with the runtime connection's role (empty list = safe)."""
    problems: list[str] = []
    with connections[using].cursor() as cursor:
        cursor.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        row = cursor.fetchone()
        if row is None:
            return ["cannot inspect current role"]
        superuser, bypass = row
        if superuser:
            problems.append("runtime role is a superuser")
        if bypass:
            problems.append("runtime role can bypass row-level security")
        cursor.execute(
            "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' "
            "AND tablename LIKE 'ipa\\_%%' AND tableowner = current_user"
        )
        owned = cursor.fetchone()
        if owned is not None and owned[0] > 0:
            problems.append("runtime role owns application tables (RLS would not apply)")
    return problems
