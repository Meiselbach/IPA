from __future__ import annotations

import logging
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.http import FileResponse, Http404, HttpRequest, JsonResponse
from django.http.response import HttpResponseBase

logger = logging.getLogger(__name__)


def csrf_failure(request: HttpRequest, reason: str = "") -> JsonResponse:
    return JsonResponse(
        {"error": {"code": "csrf_failed", "message": "CSRF verification failed", "params": {}}},
        status=403,
    )


def healthz(request: HttpRequest) -> JsonResponse:
    """Liveness: the process is up. No database access."""
    return JsonResponse({"status": "ok"})


def readyz(request: HttpRequest) -> JsonResponse:
    """Readiness: database reachable and no unapplied migrations."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        executor = MigrationExecutor(connection)
        pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
    except Exception:
        logger.exception("Readiness check failed")
        return JsonResponse({"status": "unavailable"}, status=503)
    if pending:
        return JsonResponse({"status": "migrations_pending"}, status=503)
    return JsonResponse({"status": "ok"})


def spa_index(request: HttpRequest) -> HttpResponseBase:
    """Serve the built React app for client-side routes (same origin as the API)."""
    dist: Path | None = settings.IPA_FRONTEND_DIST_DIR
    if dist is None:
        raise Http404
    index = dist / "index.html"
    if not index.is_file():
        raise Http404
    response = FileResponse(index.open("rb"), content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-cache"
    return response
