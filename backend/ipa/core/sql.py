"""SQL building blocks for database-level school isolation (ADR 0003).

Used from migrations only. Identifiers are fixed strings chosen in code, never user input.
"""

from __future__ import annotations

from django.db import migrations

CURRENT_SCHOOL_FUNCTION = """
CREATE OR REPLACE FUNCTION ipa_current_school() RETURNS uuid
LANGUAGE sql STABLE PARALLEL SAFE
AS $$ SELECT NULLIF(current_setting('app.school_id', true), '')::uuid $$;
"""

DROP_CURRENT_SCHOOL_FUNCTION = "DROP FUNCTION IF EXISTS ipa_current_school();"


def enable_school_rls(table: str) -> migrations.RunSQL:
    """Enable RLS with a single policy: rows are visible/writable only for the active school.

    Without an active school (``app.school_id`` empty) the policy matches no rows.
    """
    return migrations.RunSQL(
        sql=[
            f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;",
            f"""CREATE POLICY school_isolation ON {table}
                USING (school_id = ipa_current_school())
                WITH CHECK (school_id = ipa_current_school());""",
        ],
        reverse_sql=[
            f"DROP POLICY IF EXISTS school_isolation ON {table};",
            f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;",
        ],
    )


def school_unique_key(table: str) -> migrations.RunSQL:
    """``UNIQUE (school_id, id)`` so children can reference (school_id, id) together."""
    name = f"{table}_school_id_uniq"
    return migrations.RunSQL(
        sql=f"ALTER TABLE {table} ADD CONSTRAINT {name} UNIQUE (school_id, id);",
        reverse_sql=f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name};",
    )


def school_foreign_key(
    table: str, column: str, target: str, *, on_delete: str = "NO ACTION"
) -> migrations.RunSQL:
    """Composite FK ``(school_id, column) → target(school_id, id)``.

    The database then rejects references to rows of another school even if application code
    were wrong. NULL columns are not checked (MATCH SIMPLE), matching optional relations.
    """
    name = f"{table}_{column}_same_school_fk"
    return migrations.RunSQL(
        sql=(
            f"ALTER TABLE {table} ADD CONSTRAINT {name} FOREIGN KEY (school_id, {column}) "
            f"REFERENCES {target} (school_id, id) ON DELETE {on_delete};"
        ),
        reverse_sql=f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name};",
    )
