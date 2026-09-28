"""Database-level isolation: Row-Level Security as seen by the runtime role ``ipa_app``.

These tests bypass the application entirely and talk SQL as the least-privilege role, proving
that even buggy application code could not read or write another school's rows.
"""

from __future__ import annotations

import uuid

import pytest
from django.conf import settings
from django.db import DatabaseError, connection, transaction

from tests.conftest import SchoolWorld

pytestmark = pytest.mark.django_db


def school_tables() -> list[str]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT c.relname FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = 'public'
            JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'school_id'
            WHERE c.relkind = 'r' ORDER BY c.relname
            """
        )
        return [row[0] for row in cursor.fetchall()]


def as_app_role(school_id: uuid.UUID | None) -> None:
    with connection.cursor() as cursor:
        cursor.execute(f'SET LOCAL ROLE "{settings.DB_SESSION_ROLE}"')
        cursor.execute(
            "SELECT set_config('app.school_id', %s, true)", [str(school_id) if school_id else ""]
        )


def reset_role() -> None:
    with connection.cursor() as cursor:
        cursor.execute("RESET ROLE")
        cursor.execute("SELECT set_config('app.school_id', '', true)")


@pytest.fixture(autouse=True)
def _requires_app_role() -> None:
    if not settings.DB_SESSION_ROLE:
        pytest.skip("DB_SESSION_ROLE is required for RLS tests")


def test_every_school_table_has_rls_enabled_and_forced_through_policies() -> None:
    tables = school_tables()
    assert len(tables) >= 20
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT relname FROM pg_class WHERE relname = ANY(%s) AND NOT relrowsecurity""",
            [tables],
        )
        assert cursor.fetchall() == []
        cursor.execute(
            "SELECT DISTINCT tablename FROM pg_policies WHERE tablename = ANY(%s)", [tables]
        )
        assert {row[0] for row in cursor.fetchall()} == set(tables)


def test_runtime_role_cannot_bypass_rls() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = %s",
            [settings.DB_SESSION_ROLE],
        )
        assert cursor.fetchone() == (False, False)


def test_other_school_rows_are_invisible(world_a: SchoolWorld, world_b: SchoolWorld) -> None:
    tables = school_tables()
    with transaction.atomic():
        as_app_role(world_a.school.id)
        with connection.cursor() as cursor:
            for table in tables:
                cursor.execute(
                    f"SELECT count(*) FROM {table} WHERE school_id = %s",  # noqa: S608
                    [world_b.school.id],
                )
                assert cursor.fetchone() == (0,), f"{table} leaks rows of another school"
            cursor.execute("SELECT count(*) FROM ipa_user")
            visible_users = cursor.fetchone()[0]
        reset_role()
    assert visible_users == 7  # exactly school A's users


def test_without_school_context_nothing_is_visible(world_a: SchoolWorld) -> None:
    with transaction.atomic():
        as_app_role(None)
        with connection.cursor() as cursor:
            for table in school_tables():
                cursor.execute(f"SELECT count(*) FROM {table}")  # noqa: S608
                assert cursor.fetchone() == (0,), f"{table} readable without a school context"
        reset_role()


def test_cannot_insert_rows_for_another_school(world_a: SchoolWorld, world_b: SchoolWorld) -> None:
    with transaction.atomic():
        as_app_role(world_a.school.id)
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO ipa_notification (id, school_id, user_id, type, params, created_at,"
                " updated_at) VALUES (%s, %s, %s, 'X', '{}', now(), now())",
                [uuid.uuid4(), world_b.school.id, world_b.student.id],
            )
        reset_role()


def test_cannot_reference_another_schools_rows(world_a: SchoolWorld, world_b: SchoolWorld) -> None:
    """Composite FKs: even the owner cannot link school A data to school B objects."""
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO ipa_notification (id, school_id, user_id, type, params, created_at,"
            " updated_at) VALUES (%s, %s, %s, 'X', '{}', now(), now())",
            [uuid.uuid4(), world_a.school.id, world_b.student.id],
        )


def test_updates_and_deletes_cannot_touch_other_school(
    world_a: SchoolWorld, world_b: SchoolWorld
) -> None:
    with transaction.atomic():
        as_app_role(world_a.school.id)
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE ipa_user SET full_name = 'x' WHERE school_id = %s", [world_b.school.id]
            )
            assert cursor.rowcount == 0
            cursor.execute("DELETE FROM ipa_notification WHERE school_id = %s", [world_b.school.id])
            assert cursor.rowcount == 0
        reset_role()


def test_audit_log_is_append_only_for_runtime_role(world_a: SchoolWorld) -> None:
    with transaction.atomic():
        as_app_role(world_a.school.id)
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("UPDATE ipa_audit_event SET action = 'tampered'")
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("DELETE FROM ipa_audit_event")
        reset_role()


def test_audit_trigger_blocks_owner_updates(world_a: SchoolWorld) -> None:
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("UPDATE ipa_audit_event SET action = 'tampered'")


def test_runtime_role_cannot_create_or_rename_schools(world_a: SchoolWorld) -> None:
    with transaction.atomic():
        as_app_role(world_a.school.id)
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(
                "UPDATE ipa_school SET slug = 'hijack' WHERE id = %s", [world_a.school.id]
            )
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO ipa_school (id, slug, name, status, timezone, default_language,"
                " teaching_weekdays, enforce_capacity, primary_color, created_at, updated_at)"
                " VALUES (%s, 'x-school', 'X', 'ACTIVE', 'UTC', 'ca', '{0}', false, '#000000',"
                " now(), now())",
                [uuid.uuid4()],
            )
        reset_role()


def test_school_settings_update_limited_to_own_school(
    world_a: SchoolWorld, world_b: SchoolWorld
) -> None:
    with transaction.atomic():
        as_app_role(world_a.school.id)
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE ipa_school SET name = 'renamed' WHERE id = %s", [world_b.school.id]
            )
            assert cursor.rowcount == 0
            cursor.execute(
                "UPDATE ipa_school SET name = 'renamed' WHERE id = %s", [world_a.school.id]
            )
            assert cursor.rowcount == 1
        reset_role()
