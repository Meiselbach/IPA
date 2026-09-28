from __future__ import annotations

import datetime as dt
import uuid

from django.http import HttpRequest
from ninja import Query, Router, Schema

from ipa.accounts.models import User
from ipa.audit.models import AuditEvent
from ipa.core.permissions import Perm
from ipa.core.schemas import ERRORS, Page, PageParams, paginate
from ipa.core.security import requires

router = Router()


class AuditEventOut(Schema):
    id: uuid.UUID
    created_at: dt.datetime
    action: str
    outcome: str
    actor_id: uuid.UUID | None
    actor_name: str | None
    target_type: str
    target_id: str
    metadata: dict[str, object]
    ip_address: str | None
    request_id: str


@router.get("", response={200: Page[AuditEventOut], **ERRORS})
@requires(Perm.AUDIT_VIEW)
def list_audit_events(
    request: HttpRequest,
    page: Query[PageParams],
    action: str | None = None,
    actor_id: uuid.UUID | None = None,
    target_id: str | None = None,
    since: dt.datetime | None = None,
    until: dt.datetime | None = None,
) -> dict[str, object]:
    # RLS limits this table to the current school; the explicit filter documents intent.
    qs = AuditEvent.objects.exclude(school_id__isnull=True)
    if action:
        qs = qs.filter(action__startswith=action)
    if actor_id:
        qs = qs.filter(actor_id=actor_id)
    if target_id:
        qs = qs.filter(target_id=target_id)
    if since:
        qs = qs.filter(created_at__gte=since)
    if until:
        qs = qs.filter(created_at__lte=until)
    result = paginate(qs.order_by("-created_at"), page)
    events: list[AuditEvent] = result["items"]  # type: ignore[assignment]
    names = dict(
        User.objects.filter(pk__in={e.actor_id for e in events if e.actor_id}).values_list(
            "id", "full_name"
        )
    )
    result["items"] = [
        {
            "id": e.id,
            "created_at": e.created_at,
            "action": e.action,
            "outcome": e.outcome,
            "actor_id": e.actor_id,
            "actor_name": names.get(e.actor_id) if e.actor_id else None,
            "target_type": e.target_type,
            "target_id": e.target_id,
            "metadata": e.metadata,
            "ip_address": e.ip_address,
            "request_id": e.request_id,
        }
        for e in events
    ]
    return result
