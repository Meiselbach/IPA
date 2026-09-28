"""Error model shared by all API endpoints.

Every error response has the shape ``{"error": {"code", "message", "params"}}``. ``code`` is a
stable identifier the frontend translates (ADR 0008); ``message`` is an English fallback for
logs and API consumers. Error bodies never echo submitted values.
"""

from __future__ import annotations

from typing import Any


class ApiError(Exception):
    status_code = 400
    default_code = "bad_request"

    def __init__(
        self,
        code: str | None = None,
        message: str = "",
        *,
        params: dict[str, Any] | None = None,
        status: int | None = None,
    ) -> None:
        self.code = code or self.default_code
        self.message = message or self.code.replace("_", " ").replace(".", ": ")
        self.params = params or {}
        if status is not None:
            self.status_code = status
        super().__init__(self.message)

    def body(self) -> dict[str, Any]:
        return {"error": {"code": self.code, "message": self.message, "params": self.params}}


class NotFound(ApiError):
    status_code = 404
    default_code = "not_found"


class Forbidden(ApiError):
    status_code = 403
    default_code = "forbidden"


class Unauthenticated(ApiError):
    status_code = 401
    default_code = "unauthenticated"


class Conflict(ApiError):
    status_code = 409
    default_code = "conflict"


class BusinessRuleViolation(ApiError):
    """A request that is well-formed but not allowed by a business rule."""

    status_code = 422
    default_code = "rule_violation"


class TooManyRequests(ApiError):
    status_code = 429
    default_code = "too_many_requests"
