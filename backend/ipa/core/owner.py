"""Owner-mode database access for audited platform operations (never used by web requests).

Creating or deleting schools, importing legacy data and retention purges need privileges the
runtime role deliberately lacks. Management commands wrap such work in :func:`owner_mode`,
which routes all ORM queries to the ``migrator`` connection (owner role) when configured.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from django.conf import settings

_active_alias: ContextVar[str | None] = ContextVar("ipa_owner_alias", default=None)


def owner_alias() -> str:
    return "migrator" if "migrator" in settings.DATABASES else "default"


def current_alias() -> str:
    return _active_alias.get() or "default"


def in_owner_mode() -> bool:
    return _active_alias.get() is not None


@contextmanager
def owner_mode() -> Iterator[str]:
    token = _active_alias.set(owner_alias())
    try:
        yield owner_alias()
    finally:
        _active_alias.reset(token)


class OwnerModeRouter:
    """Routes ORM queries to the owner connection while :func:`owner_mode` is active."""

    def db_for_read(self, model: Any, **hints: Any) -> str | None:
        return _active_alias.get()

    def db_for_write(self, model: Any, **hints: Any) -> str | None:
        return _active_alias.get()

    def allow_relation(self, obj1: Any, obj2: Any, **hints: Any) -> bool:
        return True

    def allow_migrate(self, db: str, app_label: str, **hints: Any) -> bool:
        return True
