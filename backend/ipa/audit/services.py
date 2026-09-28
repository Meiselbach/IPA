"""Audit trail: who did what, to which object, when, and from where.

Call :func:`record` from services for sensitive reads and writes, authentication events,
permission changes, exports and administrative actions. Never pass passwords, tokens,
free-text notes or full payloads in ``metadata``.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from django.http import HttpRequest

from ipa.audit.models import AuditEvent
from ipa.core.middleware import request_id_var
from ipa.core.security import client_ip
from ipa.core.tenancy import current_school_id

logger = logging.getLogger("ipa.audit")

_FORBIDDEN_KEY_PARTS = ("password", "token", "secret", "note", "cookie", "session")


def _clean(metadata: dict[str, Any] | None) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, raw in (metadata or {}).items():
        if any(part in key.lower() for part in _FORBIDDEN_KEY_PARTS):
            continue
        value: Any = raw
        if isinstance(raw, uuid.UUID):
            value = str(raw)
        elif isinstance(raw, (list, tuple, set)):
            value = [str(v) if isinstance(v, uuid.UUID) else v for v in raw]
        cleaned[key] = value
    return cleaned


def record(
    action: str,
    *,
    request: HttpRequest | None = None,
    actor_id: uuid.UUID | None = None,
    target_type: str = "",
    target_id: uuid.UUID | str | None = None,
    metadata: dict[str, Any] | None = None,
    outcome: str = "success",
    school_id: uuid.UUID | None = None,
) -> AuditEvent:
    if actor_id is None and request is not None:
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            actor_id = user.id
    event = AuditEvent.objects.create(
        school_id=school_id or current_school_id(),
        action=action,
        outcome=outcome,
        actor_id=actor_id,
        target_type=target_type,
        target_id=str(target_id) if target_id else "",
        metadata=_clean(metadata),
        ip_address=client_ip(request) if request is not None else None,
        user_agent=(request.headers.get("User-Agent", "")[:200] if request is not None else ""),
        request_id=request_id_var.get() if request_id_var.get() != "-" else "",
    )
    logger.info("audit %s %s %s", action, outcome, target_type)
    return event
