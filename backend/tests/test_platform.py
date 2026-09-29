"""Configuration validation, logging redaction, headers, health checks, migrations, commands."""

from __future__ import annotations

import io
import logging
import os
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from django.conf import settings
from django.core.management import call_command
from django.test import Client
from pydantic import SecretStr

from config.env import Env, _format_errors, database_config
from ipa.accounts.models import User
from ipa.core.csv_safe import render_csv, safe_cell
from ipa.core.logging import RedactionFilter, redact
from ipa.core.tenancy import school_context
from tests.conftest import ApiClient, SchoolWorld

SECRET = "super-secret-database-password"


def _env(**overrides: str) -> dict[str, str]:
    base = {
        "IPA_ENV": "production",
        "SECRET_KEY": "x" * 64,
        "DATABASE_URL": f"postgresql://ipa_app:{SECRET}@db.example:5432/ipa",
        "EMAIL_MODE": "smtp",
        "SMTP_HOST": "smtp.example",
        "PUBLIC_BASE_URL": "https://ipa.example",
        "DB_SESSION_ROLE": "",
    }
    base.update(overrides)
    return base


def test_valid_production_configuration() -> None:
    with mock.patch.dict(os.environ, _env(), clear=True):
        env = Env(_env_file=None)  # type: ignore[call-arg]
    assert env.is_shared_environment
    assert env.api_docs_enabled is False


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"SECRET_KEY": "short"}, "SECRET_KEY must be at least 50"),
        ({"EMAIL_MODE": "file"}, "EMAIL_MODE"),
        ({"PUBLIC_BASE_URL": "http://ipa.example"}, "https://"),
        ({"DB_SESSION_ROLE": "ipa_app"}, "DB_SESSION_ROLE"),
        ({"DATABASE_URL": f"mysql://u:{SECRET}@h/db"}, "postgresql"),
    ],
)
def test_invalid_configuration_is_rejected_without_leaking_values(
    overrides: dict[str, str], fragment: str
) -> None:
    from pydantic import ValidationError

    with (
        mock.patch.dict(os.environ, _env(**overrides), clear=True),
        pytest.raises(ValidationError) as info,
    ):
        Env(_env_file=None)  # type: ignore[call-arg]
    message = _format_errors(info.value)
    assert fragment in message
    assert SECRET not in message
    assert "x" * 64 not in message


def test_missing_required_values_are_named() -> None:
    from pydantic import ValidationError

    with (
        mock.patch.dict(os.environ, {"IPA_ENV": "local"}, clear=True),
        pytest.raises(ValidationError) as info,
    ):
        Env(_env_file=None)  # type: ignore[call-arg]
    message = _format_errors(info.value)
    assert "SECRET_KEY" in message
    assert "DATABASE_URL" in message


def test_database_url_parsing_drops_pooler_flag() -> None:
    config = database_config(
        SecretStr("postgresql://user:p%40ss@host:6543/db?pgbouncer=true&sslmode=require"),
        conn_max_age=0,
    )
    assert config["PASSWORD"] == "p@ss"
    assert config["PORT"] == "6543"
    assert config["OPTIONS"] == {"sslmode": "require"}


def test_production_password_hasher_is_argon2() -> None:
    from config import settings as base_settings

    assert base_settings.PASSWORD_HASHERS[0].endswith("Argon2PasswordHasher")


def test_log_redaction() -> None:
    text = redact(
        "login alumne@escola.cat password=hunter2 token: abcdefghijklmnopqrstuvwxyz0123456789ABCD"
    )
    assert "alumne@escola.cat" not in text
    assert "hunter2" not in text
    assert "abcdefghijklmnopqrstuvwxyz0123456789ABCD" not in text
    record = logging.LogRecord("x", logging.INFO, "f", 1, "user %s failed", ("a@b.cat",), None)
    RedactionFilter().filter(record)
    assert record.getMessage() == "user [email] failed"


def test_csv_cells_are_neutralised() -> None:
    for dangerous in ["=1+1", "+cmd", "-2", "@SUM(A1)", "\tx"]:
        assert safe_cell(dangerous).startswith("'")
    assert safe_cell("Normal") == "Normal"
    assert render_csv(["a"], [["=x"]]).startswith("﻿")


def test_health_endpoints(db: object) -> None:
    client = Client()
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ok"}


def test_security_headers_on_api(world_a: SchoolWorld) -> None:
    response = ApiClient(world_a.student).client.get("/api/v1/auth/me")
    assert response["Cache-Control"] == "no-store"
    assert "default-src 'self'" in response["Content-Security-Policy"]
    assert response["X-Frame-Options"] == "DENY"
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["X-Request-ID"]


def test_unknown_school_public_endpoint(db: object) -> None:
    assert Client().get("/api/v1/public/schools/no-school").status_code == 404


def test_no_missing_migrations(db: object) -> None:
    out = io.StringIO()
    call_command("makemigrations", "--check", "--dry-run", stdout=out)


def test_check_isolation_command(db: object) -> None:
    out = io.StringIO()
    call_command("check_isolation", stdout=out)
    assert "OK" in out.getvalue()


def test_seed_demo_and_delete_school(db: object, tmp_path: object) -> None:
    out = io.StringIO()
    # Never touch the developer's real backend/.local/demo-credentials.txt from a test.
    credentials = Path(str(tmp_path)) / "demo-credentials.txt"
    call_command("seed_demo", credentials_file=credentials, stdout=out)
    assert "institut-demo-nord" in out.getvalue()
    assert "Shared demo password" in credentials.read_text(encoding="utf-8")
    call_command("delete_school", slug="institut-demo-sud", confirm="institut-demo-sud", stdout=out)
    from ipa.core.owner import owner_mode
    from ipa.schools.models import School

    with owner_mode():
        assert list(School.objects.values_list("slug", flat=True)) == ["institut-demo-nord"]


def test_seed_demo_refuses_production(db: object) -> None:
    from django.core.management.base import CommandError

    from config.env import Environment

    with (
        mock.patch.object(settings, "IPA_ENV", Environment.PRODUCTION),
        pytest.raises(CommandError),
    ):
        call_command("seed_demo")


def test_openapi_export(tmp_path: object) -> None:
    import json
    from pathlib import Path

    target = Path(str(tmp_path)) / "openapi.json"
    call_command("export_openapi", output=str(target), stdout=io.StringIO())
    schema = json.loads(target.read_text(encoding="utf-8"))
    assert "/api/v1/auth/login" in schema["paths"]
    assert schema["components"]["securitySchemes"]


def test_create_school_command_invites_admin(
    db: object, django_capture_on_commit_callbacks
) -> None:  # type: ignore[no-untyped-def]
    from django.core import mail

    from ipa.accounts.models import User
    from ipa.core.owner import owner_mode
    from ipa.core.tenancy import school_context
    from ipa.schools.models import School

    out = io.StringIO()
    with django_capture_on_commit_callbacks(execute=True):
        call_command(
            "create_school",
            slug="institut-nou",
            name="Institut Nou",
            admin_email="direccio@institut-nou.test",
            admin_name="Direcció Nou",
            stdout=out,
        )
    assert "created" in out.getvalue()
    assert "Demo" not in mail.outbox[0].subject
    assert "/institut-nou/activate#token=" in mail.outbox[0].body
    with owner_mode():
        school = School.objects.get(slug="institut-nou")
        with school_context(school.id):
            admin = User.objects.get(email="direccio@institut-nou.test")
            assert admin.status == User.Status.INVITED
            assert not admin.has_usable_password()
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("create_school", slug="institut-nou", name="Dup", stdout=out)


def test_housekeeping_runs(world_a: SchoolWorld) -> None:
    out = io.StringIO()
    call_command("housekeeping", stdout=out)
    assert "Removed" in out.getvalue()


def test_spa_fallback_never_serves_html_for_assets(
    db: object, tmp_path: object, settings: object
) -> None:
    from pathlib import Path

    dist = Path(str(tmp_path))
    (dist / "index.html").write_text("<!doctype html><title>IPA</title>", encoding="utf-8")
    settings.IPA_FRONTEND_DIST_DIR = dist  # type: ignore[attr-defined]
    client = Client()
    assert client.get("/institut-demo/login").status_code == 200
    assert client.get("/app/admin/users").status_code == 200
    assert client.get("/assets/index-missing.js").status_code == 404
    assert client.get("/favicon-missing.svg").status_code == 404


def test_names_sort_naturally_regardless_of_database_collation(world_a: Any, as_user: Any) -> None:
    # The local database uses the C locale, which would put "Èric" after "Tomàs".
    with school_context(world_a.school.id):
        for name, email in [("Tomàs Prova", "t"), ("Èric Prova", "e"), ("Àlex Prova", "a")]:
            User.objects.create(email=f"{email}@escola-a.test", full_name=name)
    names = [u["full_name"] for u in as_user(world_a.admin).get("users", limit=200).json()["items"]]
    wanted = ["Àlex Prova", "Èric Prova", "Tomàs Prova"]
    assert [n for n in names if n in wanted] == wanted


def test_delete_school_covers_every_school_table() -> None:
    """A new school-owned table must be added to delete_school's deletion order."""
    from django.apps import apps

    from ipa.core.management.commands.delete_school import TABLES_IN_DELETE_ORDER
    from ipa.core.models import SchoolScopedModel

    school_tables = {
        model._meta.db_table
        for model in apps.get_models()
        if issubclass(model, SchoolScopedModel) and model._meta.db_table != "ipa_audit_event"
    }
    assert school_tables == set(TABLES_IN_DELETE_ORDER)
