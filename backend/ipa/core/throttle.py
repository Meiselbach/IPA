"""Brute-force protection backed by the database (works across processes, no Redis needed).

Keys are HMAC-SHA256 digests of (purpose, identifier) so no email address or IP address is
stored in clear. Rows are locked with SELECT … FOR UPDATE to count concurrent failures
correctly.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from django.utils.crypto import salted_hmac

from ipa.core.models import ThrottleBucket


@dataclass(frozen=True)
class Limit:
    max_failures: int
    window: timedelta
    lockout: timedelta


def login_limit() -> Limit:
    return Limit(
        max_failures=settings.IPA_LOGIN_MAX_FAILURES,
        window=timedelta(minutes=settings.IPA_LOGIN_LOCKOUT_MINUTES),
        lockout=timedelta(minutes=settings.IPA_LOGIN_LOCKOUT_MINUTES),
    )


# Per-IP limits are looser: a whole class may share one public IP address.
IP_LIMIT = Limit(max_failures=50, window=timedelta(minutes=15), lockout=timedelta(minutes=15))
# Requests that send emails (reset / resend) are limited per target and per IP.
EMAIL_REQUEST_LIMIT = Limit(max_failures=5, window=timedelta(hours=1), lockout=timedelta(hours=1))


def bucket_key(purpose: str, identifier: str) -> str:
    return salted_hmac("ipa.throttle", f"{purpose}:{identifier}", algorithm="sha256").hexdigest()


def is_locked(key: str) -> bool:
    bucket = ThrottleBucket.objects.filter(key=key).first()
    return bool(bucket and bucket.locked_until and bucket.locked_until > timezone.now())


def register_failure(key: str, limit: Limit) -> bool:
    """Count one failure; returns True if the key is (now) locked."""
    now = timezone.now()
    bucket, _ = ThrottleBucket.objects.select_for_update().get_or_create(
        key=key, defaults={"window_started_at": now}
    )
    if bucket.window_started_at + limit.window < now:
        bucket.failures = 0
        bucket.window_started_at = now
        bucket.locked_until = None
    bucket.failures += 1
    if bucket.failures >= limit.max_failures:
        bucket.locked_until = now + limit.lockout
    bucket.save()
    return bucket.locked_until is not None and bucket.locked_until > now


def clear(key: str) -> None:
    ThrottleBucket.objects.filter(key=key).delete()


def purge_expired() -> int:
    """Housekeeping (run daily): remove buckets that are neither locked nor in a window."""
    cutoff = timezone.now() - timedelta(days=1)
    deleted, _ = (
        ThrottleBucket.objects.filter(window_started_at__lt=cutoff)
        .exclude(locked_until__gt=timezone.now())
        .delete()
    )
    return deleted
