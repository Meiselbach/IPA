from __future__ import annotations

import datetime as dt
import uuid

from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Query, Router, Schema

from ipa.core.schemas import ERRORS, OkOut, Page, PageParams, paginate
from ipa.core.security import principal, requires
from ipa.notifications.models import Notification

router = Router()


class NotificationOut(Schema):
    id: uuid.UUID
    type: str
    params: dict[str, object]
    read_at: dt.datetime | None
    created_at: dt.datetime


class UnreadCountOut(Schema):
    unread: int


@router.get("", response={200: Page[NotificationOut], **ERRORS})
@requires()
def list_notifications(
    request: HttpRequest, page: Query[PageParams], unread_only: bool = False
) -> dict[str, object]:
    qs = Notification.objects.filter(user=principal(request).user)
    if unread_only:
        qs = qs.filter(read_at__isnull=True)
    return paginate(qs.order_by("-created_at"), page)


@router.get("/unread-count", response={200: UnreadCountOut, **ERRORS})
@requires()
def unread_count(request: HttpRequest) -> UnreadCountOut:
    count = Notification.objects.filter(user=principal(request).user, read_at__isnull=True).count()
    return UnreadCountOut(unread=count)


@router.post("/{uuid:notification_id}/read", response={200: OkOut, **ERRORS})
@requires()
def mark_read(request: HttpRequest, notification_id: uuid.UUID) -> OkOut:
    notification = get_object_or_404(
        Notification.objects, pk=notification_id, user=principal(request).user
    )
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at", "updated_at"])
    return OkOut()


@router.post("/read-all", response={200: OkOut, **ERRORS})
@requires()
def mark_all_read(request: HttpRequest) -> OkOut:
    Notification.objects.filter(user=principal(request).user, read_at__isnull=True).update(
        read_at=timezone.now()
    )
    return OkOut()
