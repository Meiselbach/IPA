"""School (tenant) context.

The current school is held in a context variable (application-level scoping) and mirrored
into the transaction-local PostgreSQL setting ``app.school_id`` that Row-Level Security
policies read (database-level scoping). Both must agree; see ADR 0003.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from django.conf import settings
from django.db import connections, transaction

_current_school: ContextVar[uuid.UUID | None] = ContextVar("ipa_current_school", default=None)

GUC_NAME = "app.school_id"


class TenancyError(RuntimeError):
    """Raised when school-scoped data is accessed without (or with a conflicting) context."""


def current_school_id() -> uuid.UUID | None:
    return _current_school.get()


def require_school_id() -> uuid.UUID:
    school_id = _current_school.get()
    if school_id is None:
        raise TenancyError("No school context is active")
    return school_id


def _apply_database_context(school_id: uuid.UUID | None, *, using: str = "default") -> None:
    connection = connections[using]
    if not connection.in_atomic_block:
        raise TenancyError("The school context can only be set inside a transaction")
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT set_config(%s, %s, true)",
            [GUC_NAME, str(school_id) if school_id else ""],
        )


def activate_school(school_id: uuid.UUID, *, using: str = "default") -> None:
    """Bind the current transaction and context to ``school_id``.

    Used by the request middleware (authenticated requests) and by public endpoints that
    identify the school from the request (login, activation, password reset).
    """
    active = _current_school.get()
    if active is not None and active != school_id:
        raise TenancyError("A different school is already active in this context")
    _current_school.set(school_id)
    _apply_database_context(school_id, using=using)


def apply_session_role(*, using: str = "default") -> None:
    """Optionally switch to the least-privilege role for this transaction (local/test only)."""
    role = settings.DB_SESSION_ROLE
    if role:
        with connections[using].cursor() as cursor:
            cursor.execute(f'SET LOCAL ROLE "{_quote_ident(role)}"')


def reset_transaction_state(*, using: str = "default") -> None:
    """Undo SET LOCAL effects when still inside an outer transaction (only happens in tests)."""
    connection = connections[using]
    if connection.in_atomic_block and not connection.needs_rollback:
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config(%s, '', true)", [GUC_NAME])
            if settings.DB_SESSION_ROLE:
                cursor.execute("RESET ROLE")


def _quote_ident(value: str) -> str:
    if not value.replace("_", "").isalnum():
        raise TenancyError("Invalid database role name")
    return value


@contextmanager
def school_context(school_id: uuid.UUID, *, using: str = "default") -> Iterator[None]:
    """Run a block (management command, job, test) inside one school's context."""
    token = _current_school.set(None)
    try:
        with transaction.atomic(using=using):
            apply_session_role(using=using)
            activate_school(school_id, using=using)
            try:
                yield
            finally:
                reset_transaction_state(using=using)
    finally:
        _current_school.reset(token)


@contextmanager
def no_school_context() -> Iterator[None]:
    """Temporarily clear the context variable (e.g. for platform-level lookups)."""
    token = _current_school.set(None)
    try:
        yield
    finally:
        _current_school.reset(token)
