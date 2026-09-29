"""The HTTP API: one Ninja instance, deny-by-default authentication, uniform errors."""

from __future__ import annotations

import logging
from typing import Any

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.db import IntegrityError, transaction
from django.http import Http404, HttpRequest, HttpResponse
from ninja import NinjaAPI
from ninja.errors import AuthenticationError, HttpError
from ninja.errors import ValidationError as NinjaValidationError

from ipa.core.errors import ApiError
from ipa.core.middleware import request_id_var
from ipa.core.security import SessionPrincipalAuth

logger = logging.getLogger("ipa.api")

_SAFE_CTX_KEYS = {"min_length", "max_length", "ge", "le", "gt", "lt", "pattern", "expected"}

api = NinjaAPI(
    title="IPA Platform API",
    version="1.0.0",
    description=(
        "API of the IPA (Itineraris Personals d'Aprenentatge) platform. Authentication uses a "
        "session cookie; state-changing requests need the X-CSRFToken header."
    ),
    auth=SessionPrincipalAuth(),
    urls_namespace="api-v1",
    docs_url="/docs" if settings.IPA_API_DOCS_ENABLED else None,
    openapi_url="/openapi.json" if settings.IPA_API_DOCS_ENABLED else None,
)


def _error(
    request: HttpRequest, status: int, code: str, message: str, params: dict[str, Any] | None = None
) -> HttpResponse:
    transaction.set_rollback(True)  # never persist partial work of a failed request
    return api.create_response(
        request,
        {"error": {"code": code, "message": message, "params": params or {}}},
        status=status,
    )


@api.exception_handler(ApiError)
def on_api_error(request: HttpRequest, exc: ApiError) -> HttpResponse:
    return _error(request, exc.status_code, exc.code, exc.message, exc.params)


@api.exception_handler(NinjaValidationError)
def on_validation_error(request: HttpRequest, exc: NinjaValidationError) -> HttpResponse:
    # Only locations and error types: submitted values (possibly passwords) are never echoed.
    fields = [
        {
            "loc": [str(part) for part in error.get("loc", []) if part not in {"body", "payload"}],
            "type": error.get("type", "invalid"),
            "ctx": {
                key: value
                for key, value in (error.get("ctx") or {}).items()
                if key in _SAFE_CTX_KEYS and isinstance(value, (int, float, str))
            },
        }
        for error in exc.errors
    ]
    return _error(request, 422, "validation_error", "Invalid request", {"fields": fields})


@api.exception_handler(AuthenticationError)
def on_auth_error(request: HttpRequest, exc: AuthenticationError) -> HttpResponse:
    return _error(request, 401, "unauthenticated", "Authentication required")


@api.exception_handler(HttpError)
def on_http_error(request: HttpRequest, exc: HttpError) -> HttpResponse:
    code = {401: "unauthenticated", 403: "forbidden", 404: "not_found"}.get(
        exc.status_code, "error"
    )
    return _error(request, exc.status_code, code, code.replace("_", " "))


@api.exception_handler(Http404)
def on_http404(request: HttpRequest, exc: Exception) -> HttpResponse:
    return _error(request, 404, "not_found", "Not found")


@api.exception_handler(ObjectDoesNotExist)
def on_does_not_exist(request: HttpRequest, exc: Exception) -> HttpResponse:
    return _error(request, 404, "not_found", "Not found")


@api.exception_handler(DjangoPermissionDenied)
def on_permission_denied(request: HttpRequest, exc: Exception) -> HttpResponse:
    return _error(request, 403, "forbidden", "Forbidden")


@api.exception_handler(IntegrityError)
def on_integrity_error(request: HttpRequest, exc: IntegrityError) -> HttpResponse:
    logger.warning("Integrity error in %s", request.path)
    return _error(request, 409, "conflict", "The request conflicts with existing data")


@api.exception_handler(Exception)
def on_unexpected(request: HttpRequest, exc: Exception) -> HttpResponse:
    logger.exception("Unhandled API error")
    return _error(
        request, 500, "internal_error", "Unexpected error", {"request_id": request_id_var.get()}
    )


def _register_routers() -> None:
    from ipa.academics.api import router as academics_router
    from ipa.accounts.api import auth_router, roles_router, users_router
    from ipa.activities.api import router as activities_router
    from ipa.assignments.api import router as assignments_router
    from ipa.audit.api import router as audit_router
    from ipa.notifications.api import router as notifications_router
    from ipa.reports.api import records_router
    from ipa.reports.api import router as reports_router
    from ipa.scheduling.api import bookings_router, space_access_router, timetable_router
    from ipa.schools.api import public_router, school_router
    from ipa.spaces.api import router as spaces_router

    api.add_router("/public", public_router, tags=["public"])
    api.add_router("/auth", auth_router, tags=["auth"])
    api.add_router("/school", school_router, tags=["school"])
    api.add_router("/users", users_router, tags=["users"])
    api.add_router("/roles", roles_router, tags=["roles"])
    api.add_router("/", academics_router, tags=["academics"])
    api.add_router("/spaces", spaces_router, tags=["spaces"])
    api.add_router("/activities", activities_router, tags=["activities"])
    api.add_router("/assignments", assignments_router, tags=["assignments"])
    api.add_router("/timetable", timetable_router, tags=["timetable"])
    api.add_router("/bookings", bookings_router, tags=["bookings"])
    api.add_router("/space-access", space_access_router, tags=["timetable"])
    api.add_router("/notifications", notifications_router, tags=["notifications"])
    api.add_router("/reports", reports_router, tags=["reports"])
    api.add_router("/records", records_router, tags=["records"])
    api.add_router("/audit-events", audit_router, tags=["audit"])


_register_routers()
