"""Authentication and deny-by-default authorisation for API operations (ADR 0004)."""

from __future__ import annotations

import inspect
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import wraps
from typing import TYPE_CHECKING, Any, TypeVar

from django.http import HttpRequest
from ninja.security import SessionAuth
from ninja.utils import check_csrf

from ipa.core.errors import Forbidden
from ipa.core.permissions import ALL_PERMISSIONS, Perm, Scope, split
from ipa.core.tenancy import current_school_id

if TYPE_CHECKING:
    from ipa.accounts.models import User

F = TypeVar("F", bound=Callable[..., Any])

PERMISSIONS_ATTR = "_ipa_permissions"
PUBLIC_ATTR = "_ipa_public"


@dataclass(frozen=True)
class Principal:
    """The authenticated caller, resolved once per request."""

    user: User
    school_id: uuid.UUID
    permissions: frozenset[str]
    role_codes: frozenset[str] = field(default_factory=frozenset)

    @property
    def user_id(self) -> uuid.UUID:
        return self.user.id

    def has(self, permission: str) -> bool:
        return permission in self.permissions

    def has_any(self, permissions: Iterable[str]) -> bool:
        return any(p in self.permissions for p in permissions)

    def scopes(self, base: str) -> set[Scope]:
        """Scopes granted for a permission family, e.g. ``scopes("assignments.view")``."""
        found: set[Scope] = set()
        for code in self.permissions:
            code_base, scope = split(code)
            if code_base == base and scope is not None:
                found.add(scope)
        return found


def load_principal(user: User) -> Principal:
    from ipa.accounts.models import Role  # local import: avoid app-loading cycles

    roles = Role.objects.filter(user_roles__user=user).values_list("code", "permissions")
    codes: set[str] = set()
    perms: set[str] = set()
    for code, role_permissions in roles:
        codes.add(code)
        perms.update(p for p in role_permissions if p in ALL_PERMISSIONS)
    school_id = current_school_id()
    if school_id is None or school_id != user.school_id:
        raise Forbidden()  # invariant: sessions are bound to the active school
    return Principal(
        user=user, school_id=school_id, permissions=frozenset(perms), role_codes=frozenset(codes)
    )


class SessionPrincipalAuth(SessionAuth):
    """Cookie-session authentication with CSRF enforcement on unsafe methods."""

    def authenticate(self, request: HttpRequest, key: str | None) -> Principal | None:
        user = request.user
        if not user.is_authenticated or current_school_id() is None:
            return None
        cached: Principal | None = getattr(request, "_ipa_principal", None)
        if cached is None:
            cached = load_principal(user)  # type: ignore[arg-type]
            request._ipa_principal = cached  # type: ignore[attr-defined]
        return cached


def principal(request: HttpRequest) -> Principal:
    value = getattr(request, "auth", None)
    if not isinstance(value, Principal):  # pragma: no cover - guarded by the auth class
        raise Forbidden()
    return value


def requires(*permissions: Perm | str) -> Callable[[F], F]:
    """Declare the permissions an operation needs (any of them suffices).

    ``@requires()`` with no arguments means "any authenticated user of the school".
    Object-level checks still happen in selectors/services.
    """
    needed = tuple(str(p) for p in permissions)

    def decorator(func: F) -> F:
        @wraps(func)
        def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
            caller = principal(request)
            if needed and not caller.has_any(needed):
                raise Forbidden()
            return func(request, *args, **kwargs)

        setattr(wrapper, PERMISSIONS_ATTR, needed)
        # Ninja resolves string annotations with the *wrapper's* module globals; give it the
        # fully evaluated signature of the wrapped view instead.
        wrapper.__signature__ = inspect.signature(func, eval_str=True)  # type: ignore[attr-defined]
        return wrapper  # type: ignore[return-value]

    return decorator


def public(func: F) -> F:
    """Mark an operation as intentionally unauthenticated (must also use ``auth=None``)."""
    setattr(func, PUBLIC_ATTR, True)
    return func


def enforce_csrf(request: HttpRequest) -> None:
    """CSRF check for public state-changing endpoints (login, reset, activation)."""
    if check_csrf(request) is not None:
        raise Forbidden("csrf_failed", "CSRF verification failed")


def client_ip(request: HttpRequest) -> str | None:
    from django.conf import settings

    if settings.IPA_TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None
