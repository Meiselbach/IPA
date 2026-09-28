"""Logging filters: request context and redaction of personal data and secrets."""

from __future__ import annotations

import logging
import re
from typing import Any

from pythonjsonlogger.json import JsonFormatter

from ipa.core.middleware import request_id_var
from ipa.core.tenancy import current_school_id

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_SECRET_KV_RE = re.compile(
    r"(?i)\b(password|passwd|secret|token|authorization|cookie|sessionid|ipa_session|csrftoken)"
    r"(\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;&]+)"
)
_LONG_TOKEN_RE = re.compile(r"\b[A-Za-z0-9_-]{32,}\b")


def redact(text: str) -> str:
    text = _SECRET_KV_RE.sub(r"\1\2[redacted]", text)
    text = _EMAIL_RE.sub("[email]", text)
    return _LONG_TOKEN_RE.sub("[token]", text)


class RedactionFilter(logging.Filter):
    """Renders the message once, redacts it, and drops the raw arguments."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            message = str(record.msg)
        record.msg = redact(message)
        record.args = None
        if record.exc_text:
            record.exc_text = redact(record.exc_text)
        return True


class RedactingJsonFormatter(JsonFormatter):
    """Exception text (e.g. database errors quoting key values) is redacted as well."""

    def formatException(self, ei: Any) -> str:
        return redact(str(super().formatException(ei)))


class RedactingTextFormatter(logging.Formatter):
    def formatException(self, ei: Any) -> str:
        return redact(super().formatException(ei))


class RequestContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        school = current_school_id()
        record.school_id = str(school) if school else "-"
        return True
