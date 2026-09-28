"""Typed, validated configuration loaded from environment variables.

Every setting the application needs comes from here. Validation happens at import time
(startup); errors name the offending variables but never print their values, so secrets
cannot leak into logs or terminals.
"""

from __future__ import annotations

import sys
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from urllib.parse import parse_qsl, unquote, urlsplit

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    DEMO = "demo"
    STAGING = "staging"
    PRODUCTION = "production"


class EmailMode(StrEnum):
    FILE = "file"
    CONSOLE = "console"
    SMTP = "smtp"
    MEMORY = "memory"


def _split_csv(value: object) -> object:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


CsvList = Annotated[list[str], NoDecode]


class Env(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    IPA_ENV: Environment = Environment.LOCAL
    SECRET_KEY: SecretStr
    SECRET_KEY_FALLBACKS: CsvList = Field(default_factory=list)

    # Runtime connection: MUST use the least-privilege application role in shared environments.
    DATABASE_URL: SecretStr
    # Owner connection used only for `migrate` / privileged maintenance commands.
    MIGRATION_DATABASE_URL: SecretStr | None = None
    DB_APP_ROLE: str = "ipa_app"
    # Optional: `SET LOCAL ROLE` at the start of every request transaction. Used by the test
    # suite so API tests run under the real least-privilege role. Leave empty in deployments.
    DB_SESSION_ROLE: str = ""
    DB_CONN_MAX_AGE: int = 0

    ALLOWED_HOSTS: CsvList = Field(default_factory=lambda: ["localhost", "127.0.0.1"])
    CSRF_TRUSTED_ORIGINS: CsvList = Field(default_factory=list)
    PUBLIC_BASE_URL: str = "http://localhost:5173"
    TRUST_PROXY_HEADERS: bool = False

    EMAIL_MODE: EmailMode = EmailMode.FILE
    EMAIL_FILE_PATH: Path = BACKEND_DIR / ".local" / "emails"
    DEFAULT_FROM_EMAIL: str = "IPA <no-reply@ipa.invalid>"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: SecretStr | None = None
    SMTP_USE_TLS: bool = True

    SESSION_IDLE_MINUTES: int = Field(default=120, ge=5, le=24 * 60)
    SESSION_ABSOLUTE_HOURS: int = Field(default=8, ge=1, le=72)
    ACTIVATION_TOKEN_HOURS: int = Field(default=72, ge=1, le=24 * 14)
    RESET_TOKEN_MINUTES: int = Field(default=60, ge=10, le=24 * 60)
    PASSWORD_MIN_LENGTH: int = Field(default=10, ge=8, le=64)
    LOGIN_MAX_FAILURES: int = Field(default=5, ge=3, le=20)
    LOGIN_LOCKOUT_MINUTES: int = Field(default=15, ge=1, le=24 * 60)

    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"
    ENABLE_API_DOCS: bool | None = None
    FRONTEND_DIST_DIR: Path | None = None

    @field_validator("ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS", "SECRET_KEY_FALLBACKS", mode="before")
    @classmethod
    def _csv(cls, value: object) -> object:
        return _split_csv(value)

    @field_validator("MIGRATION_DATABASE_URL", "SMTP_PASSWORD", mode="before")
    @classmethod
    def _empty_is_none(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("ENABLE_API_DOCS", "FRONTEND_DIST_DIR", mode="before")
    @classmethod
    def _empty_optional(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("DATABASE_URL", "MIGRATION_DATABASE_URL")
    @classmethod
    def _postgres_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and urlsplit(value.get_secret_value()).scheme not in {
            "postgres",
            "postgresql",
        }:
            raise ValueError("must be a postgresql:// URL")
        return value

    @model_validator(mode="after")
    def _environment_rules(self) -> Env:
        shared = self.IPA_ENV in {Environment.DEMO, Environment.STAGING, Environment.PRODUCTION}
        if shared:
            if len(self.SECRET_KEY.get_secret_value()) < 50:
                raise ValueError("SECRET_KEY must be at least 50 characters outside local/test")
            if self.EMAIL_MODE in {EmailMode.FILE, EmailMode.MEMORY}:
                raise ValueError("EMAIL_MODE must be 'smtp' or 'console' outside local/test")
            if not self.PUBLIC_BASE_URL.startswith("https://"):
                raise ValueError("PUBLIC_BASE_URL must use https:// outside local/test")
            if self.DB_SESSION_ROLE:
                raise ValueError("DB_SESSION_ROLE is only allowed in local/test")
        if self.EMAIL_MODE is EmailMode.SMTP and not self.SMTP_HOST:
            raise ValueError("SMTP_HOST is required when EMAIL_MODE=smtp")
        return self

    @property
    def is_shared_environment(self) -> bool:
        return self.IPA_ENV in {Environment.DEMO, Environment.STAGING, Environment.PRODUCTION}

    @property
    def api_docs_enabled(self) -> bool:
        if self.ENABLE_API_DOCS is not None:
            return self.ENABLE_API_DOCS
        return self.IPA_ENV is not Environment.PRODUCTION


def database_config(url: SecretStr, *, conn_max_age: int) -> dict[str, object]:
    """Translate a postgresql:// URL into a Django DATABASES entry (no third-party parser)."""
    parts = urlsplit(url.get_secret_value())
    options = dict(parse_qsl(parts.query))
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parts.path.lstrip("/")),
        "USER": unquote(parts.username or ""),
        "PASSWORD": unquote(parts.password or ""),
        "HOST": parts.hostname or "",
        "PORT": str(parts.port or 5432),
        "CONN_MAX_AGE": conn_max_age,
        "CONN_HEALTH_CHECKS": conn_max_age > 0,
        "OPTIONS": {k: v for k, v in options.items() if k != "pgbouncer"},
        "TEST": {"NAME": "test_" + unquote(parts.path.lstrip("/"))},
    }


def _format_errors(error: ValidationError) -> str:
    lines = ["Invalid or missing configuration (values are not shown):"]
    for item in error.errors(include_input=False, include_url=False):
        location = ".".join(str(part) for part in item["loc"]) or "configuration"
        lines.append(f"  - {location}: {item['msg']}")
    lines.append("See backend/.env.example and docs/operations/configuration.md.")
    return "\n".join(lines)


@lru_cache(maxsize=1)
def get_env() -> Env:
    try:
        return Env()  # type: ignore[call-arg]
    except ValidationError as error:
        sys.stderr.write(_format_errors(error) + "\n")
        raise SystemExit(2) from None
