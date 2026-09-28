"""Deny by default: every API operation must declare its permissions or be explicitly public."""

from __future__ import annotations

from ipa.api import api
from ipa.core.permissions import ALL_PERMISSIONS, ROLE_TEMPLATES
from ipa.core.security import PERMISSIONS_ATTR, PUBLIC_ATTR

EXPECTED_PUBLIC = {
    ("GET", "/public/schools/{slug}"),
    ("GET", "/auth/csrf"),
    ("POST", "/auth/login"),
    ("POST", "/auth/password/forgot"),
    ("POST", "/auth/password/reset"),
    ("POST", "/auth/activation/check"),
    ("POST", "/auth/activation"),
}


def _operations() -> list[tuple[str, str, object]]:
    found = []
    # Bound routers hold the operations actually served (auth resolved from the API default).
    for bound in api._get_bound_routers():
        prefix = bound.prefix
        for path, path_view in bound.path_operations.items():
            for operation in path_view.operations:
                full = (prefix.rstrip("/") + "/" + path.lstrip("/")).replace("//", "/")
                full = "/" + full.strip("/")
                for method in operation.methods:
                    found.append((method, full, operation))
    return found


def test_every_operation_declares_permissions_or_is_public() -> None:
    public = set()
    for method, path, operation in _operations():
        func = operation.view_func
        declared = hasattr(func, PERMISSIONS_ATTR)
        is_public = getattr(func, PUBLIC_ATTR, False)
        assert declared or is_public, f"{method} {path} declares neither @requires nor @public"
        if is_public:
            public.add((method, path))
            assert operation.auth_callbacks == [], f"{method} {path} is public but has auth"
        else:
            assert operation.auth_callbacks, f"{method} {path} must require authentication"
    assert public == EXPECTED_PUBLIC


def test_declared_permissions_exist() -> None:
    for method, path, operation in _operations():
        for code in getattr(operation.view_func, PERMISSIONS_ATTR, ()):
            assert code in ALL_PERMISSIONS, f"{method} {path}: unknown permission {code}"


def test_role_templates_use_known_permissions() -> None:
    for spec in ROLE_TEMPLATES.values():
        for code in spec["permissions"]:  # type: ignore[attr-defined]
            assert str(code) in ALL_PERMISSIONS
