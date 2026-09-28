"""Daily retention housekeeping (schedule it once a day in each environment).

- expired sessions (Django ``clearsessions``)
- account tokens expired or used more than 30 days ago
- throttle buckets outside their window
- read notifications older than 365 days
Audit events are NOT purged here: their retention is a documented, separate decision
(see docs/security/privacy-notes.md).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from ipa.accounts.models import AccountToken
from ipa.core import throttle
from ipa.core.owner import owner_alias, owner_mode
from ipa.notifications.models import Notification


class Command(BaseCommand):
    help = "Purge expired sessions, tokens, throttle buckets and old notifications"

    def handle(self, *args: Any, **options: Any) -> None:
        now = timezone.now()
        with owner_mode(), transaction.atomic(using=owner_alias()):
            tokens, _ = AccountToken.unscoped.filter(
                expires_at__lt=now - timedelta(days=30)
            ).delete()
            throttled = throttle.purge_expired()
            notes, _ = Notification.unscoped.filter(read_at__lt=now - timedelta(days=365)).delete()
        call_command("clearsessions")
        self.stdout.write(
            f"Removed {tokens} tokens, {throttled} throttle buckets, {notes} notifications."
        )
