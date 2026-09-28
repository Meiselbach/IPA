from __future__ import annotations

from typing import Any

from ipa.accounts.models import User
from ipa.notifications.models import Notification


def notify(user: User, notification_type: str, params: dict[str, Any]) -> Notification:
    """Store an in-app notification (type + parameters; the frontend renders the text)."""
    return Notification.objects.create(user=user, type=notification_type, params=params)
