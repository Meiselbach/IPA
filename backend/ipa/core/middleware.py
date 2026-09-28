from __future__ import annotations

import re
import time
import uuid
from collections.abc import Callable
from contextvars import ContextVar

from django.conf import settings
from django.contrib.auth import logout
from django.db import transaction
from django.http import HttpRequest, HttpResponse

from ipa.core import tenancy

SESSION_SCHOOL_KEY = "ipa_school_id"
SESSION_AUTH_AT_KEY = "ipa_auth_at"

request_id_var: ContextVar[str] = ContextVar("ipa_request_id", default="-")
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")

Handler = Callable[[HttpRequest], HttpResponse]

CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data:",
        "font-src 'self'",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)


class RequestIdMiddleware:
    """Assigns a request id (logged and returned as X-Request-ID) for support/incident work."""

    def __init__(self, get_response: Handler) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        incoming = request.headers.get("X-Request-ID", "")
        rid = (
            incoming
            if settings.IPA_TRUST_PROXY_HEADERS and _REQUEST_ID_RE.match(incoming)
            else uuid.uuid4().hex
        )
        token = request_id_var.set(rid)
        try:
            response = self.get_response(request)
        finally:
            request_id_var.reset(token)
        response["X-Request-ID"] = rid
        return response


class SecurityHeadersMiddleware:
    def __init__(self, get_response: Handler) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        is_docs = request.path.startswith("/api/v1/docs")
        if not is_docs:
            response.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        if request.path.startswith("/api/"):
            # Personal data must never be stored by browsers or proxies (shared computers).
            response["Cache-Control"] = "no-store"
            response["Pragma"] = "no-cache"
        return response


class SchoolTransactionMiddleware:
    """One transaction per request, bound to the school stored in the session.

    Public endpoints that identify the school themselves (login, activation, reset) call
    ``tenancy.activate_school`` inside this same transaction.
    """

    def __init__(self, get_response: Handler) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        with tenancy.no_school_context(), transaction.atomic():
            tenancy.apply_session_role()
            try:
                school_id = _parse_uuid(request.session.get(SESSION_SCHOOL_KEY))
                if school_id is not None:
                    tenancy.activate_school(school_id)
                return self.get_response(request)
            finally:
                tenancy.reset_transaction_state()


class SessionLifetimeMiddleware:
    """Enforces the absolute session lifetime (idle timeout is the cookie/session age)."""

    def __init__(self, get_response: Handler) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.user.is_authenticated:
            started = request.session.get(SESSION_AUTH_AT_KEY)
            expired = (
                not isinstance(started, (int, float))
                or time.time() - started > settings.IPA_SESSION_ABSOLUTE_SECONDS
            )
            if expired:
                logout(request)
        return self.get_response(request)


def _parse_uuid(value: object) -> uuid.UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return uuid.UUID(value)
    except ValueError:
        return None
