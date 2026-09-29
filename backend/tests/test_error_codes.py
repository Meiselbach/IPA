"""Every error code the API can return must be translatable by the frontend (ADR 0008)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from ipa.core.permissions import ALL_PERMISSIONS

BACKEND = Path(__file__).resolve().parent.parent
CATALOG = BACKEND.parent / "frontend" / "src" / "i18n" / "locales" / "ca.json"

RAISE_RE = re.compile(
    r"\b(?:Conflict|NotFound|Forbidden|BusinessRuleViolation|TooManyRequests|Unauthenticated|ApiError)"
    r"\(\s*\"([a-z_]+(?:\.[a-z_]+)+)\"",
    re.MULTILINE,
)
RESPONSE_RE = re.compile(r"_error\(\s*\"([a-z_]+(?:\.[a-z_]+)+)\"")
DJANGO_PASSWORD_CODES = [
    "password_too_short",
    "password_too_common",
    "password_entirely_numeric",
    "password_too_similar",
]


def _flatten(tree: dict[str, object], prefix: str = "") -> set[str]:
    keys: set[str] = set()
    for key, value in tree.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            keys |= _flatten(value, path)
        else:
            keys.add(path)
    return keys


def _codes() -> set[str]:
    codes: set[str] = set()
    for path in (BACKEND / "ipa").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        codes |= set(RAISE_RE.findall(text)) | set(RESPONSE_RE.findall(text))
    return codes


def test_error_codes_have_catalan_translations() -> None:
    keys = _flatten(json.loads(CATALOG.read_text(encoding="utf-8")))
    codes = _codes()
    assert len(codes) > 40  # the scanner really found the codes
    missing = sorted(code for code in codes if f"errors.{code}" not in keys)
    assert missing == []


def test_password_validator_codes_are_translated() -> None:
    keys = _flatten(json.loads(CATALOG.read_text(encoding="utf-8")))
    for code in DJANGO_PASSWORD_CODES:
        assert f"errors.password.{code}" in keys


def test_permission_codes_are_translated() -> None:
    keys = _flatten(json.loads(CATALOG.read_text(encoding="utf-8")))
    missing = sorted(code for code in ALL_PERMISSIONS if f"permissions.{code}" not in keys)
    assert missing == []
