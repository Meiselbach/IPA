"""Django settings. All environment-specific values come from `config.env` (validated)."""

from __future__ import annotations

from config.env import BACKEND_DIR, EmailMode, Environment, database_config, get_env

ENV = get_env()

SECRET_KEY = ENV.SECRET_KEY.get_secret_value()
SECRET_KEY_FALLBACKS = ENV.SECRET_KEY_FALLBACKS
# DEBUG stays off everywhere: debug pages would print request data (personal data, cookies).
DEBUG = False
IPA_ENV = ENV.IPA_ENV
ALLOWED_HOSTS = ENV.ALLOWED_HOSTS
CSRF_TRUSTED_ORIGINS = ENV.CSRF_TRUSTED_ORIGINS
PUBLIC_BASE_URL = ENV.PUBLIC_BASE_URL.rstrip("/")

INSTALLED_APPS = [
    "ipa.core",  # first: overrides the `migrate` command (runs as the owner role)
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "ipa.schools",
    "ipa.accounts",
    "ipa.academics",
    "ipa.spaces",
    "ipa.activities",
    "ipa.assignments",
    "ipa.scheduling",
    "ipa.notifications",
    "ipa.audit",
    "ipa.legacy",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "ipa.core.middleware.RequestIdMiddleware",
    "ipa.core.middleware.SecurityHeadersMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "ipa.core.middleware.SchoolTransactionMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "ipa.core.middleware.SessionLifetimeMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
# The API and the SPA use exact paths; slash-appending redirects would mask 404s.
APPEND_SLASH = False
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": []},
    }
]

# ------------------------------------------------------------------ database
DATABASES: dict[str, dict[str, object]] = {
    "default": database_config(ENV.DATABASE_URL, conn_max_age=ENV.DB_CONN_MAX_AGE),
}
if ENV.MIGRATION_DATABASE_URL is not None:
    DATABASES["migrator"] = database_config(ENV.MIGRATION_DATABASE_URL, conn_max_age=0)
    DATABASES["migrator"]["TEST"] = {"MIRROR": "default"}

DATABASE_ROUTERS = ["ipa.core.owner.OwnerModeRouter"]
DB_APP_ROLE = ENV.DB_APP_ROLE
DB_SESSION_ROLE = ENV.DB_SESSION_ROLE
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# ------------------------------------------------------------------ authentication
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["ipa.accounts.backends.SchoolEmailBackend"]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
        "OPTIONS": {"user_attributes": ("email", "full_name")},
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": ENV.PASSWORD_MIN_LENGTH},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
# Users are unique per (school, email); the custom backend handles this (ADR 0002).
SILENCED_SYSTEM_CHECKS = ["auth.W004"]

IPA_ACTIVATION_TOKEN_HOURS = ENV.ACTIVATION_TOKEN_HOURS
IPA_RESET_TOKEN_MINUTES = ENV.RESET_TOKEN_MINUTES
IPA_LOGIN_MAX_FAILURES = ENV.LOGIN_MAX_FAILURES
IPA_LOGIN_LOCKOUT_MINUTES = ENV.LOGIN_LOCKOUT_MINUTES
IPA_SESSION_ABSOLUTE_SECONDS = ENV.SESSION_ABSOLUTE_HOURS * 3600

# ------------------------------------------------------------------ sessions, cookies, CSRF
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_NAME = "ipa_session"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = ENV.is_shared_environment
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = ENV.SESSION_IDLE_MINUTES * 60
SESSION_SAVE_EVERY_REQUEST = True  # rolling idle timeout
SESSION_EXPIRE_AT_BROWSER_CLOSE = True  # shared school computers

CSRF_COOKIE_NAME = "ipa_csrftoken"
CSRF_COOKIE_HTTPONLY = False  # the SPA must read it to send the X-CSRFToken header
CSRF_COOKIE_SECURE = ENV.is_shared_environment
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_FAILURE_VIEW = "ipa.core.views.csrf_failure"

# ------------------------------------------------------------------ transport security
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if ENV.is_shared_environment:
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r"^healthz$", r"^readyz$"]
    SECURE_HSTS_SECONDS = 31_536_000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
if ENV.TRUST_PROXY_HEADERS:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    USE_X_FORWARDED_HOST = True
IPA_TRUST_PROXY_HEADERS = ENV.TRUST_PROXY_HEADERS
IPA_API_DOCS_ENABLED = ENV.api_docs_enabled

DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 200

# ------------------------------------------------------------------ i18n
LANGUAGE_CODE = "ca"
LANGUAGES = [("ca", "Català"), ("es", "Español"), ("en", "English")]
LOCALE_PATHS = [BACKEND_DIR / "locale"]
USE_I18N = True
TIME_ZONE = "Europe/Madrid"
USE_TZ = True

# ------------------------------------------------------------------ static files / SPA
STATIC_URL = "/static/"
STATIC_ROOT = BACKEND_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
IPA_FRONTEND_DIST_DIR = ENV.FRONTEND_DIST_DIR
if ENV.FRONTEND_DIST_DIR is not None:
    WHITENOISE_ROOT = ENV.FRONTEND_DIST_DIR
# Local development only: pick up new frontend builds without restarting the server.
WHITENOISE_AUTOREFRESH = ENV.IPA_ENV is Environment.LOCAL

# ------------------------------------------------------------------ email
DEFAULT_FROM_EMAIL = ENV.DEFAULT_FROM_EMAIL
# Deliver in a background thread (no timing oracle, no slow responses); synchronous in tests.
IPA_EMAIL_ASYNC = ENV.EMAIL_MODE is not EmailMode.MEMORY
if ENV.EMAIL_MODE is EmailMode.SMTP:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = ENV.SMTP_HOST
    EMAIL_PORT = ENV.SMTP_PORT
    EMAIL_HOST_USER = ENV.SMTP_USER
    EMAIL_HOST_PASSWORD = ENV.SMTP_PASSWORD.get_secret_value() if ENV.SMTP_PASSWORD else ""
    EMAIL_USE_TLS = ENV.SMTP_USE_TLS
    EMAIL_TIMEOUT = 10
elif ENV.EMAIL_MODE is EmailMode.CONSOLE:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
elif ENV.EMAIL_MODE is EmailMode.MEMORY:
    EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
else:
    EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
    EMAIL_FILE_PATH = ENV.EMAIL_FILE_PATH

# ------------------------------------------------------------------ logging
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_context": {"()": "ipa.core.logging.RequestContextFilter"},
        "redact": {"()": "ipa.core.logging.RedactionFilter"},
    },
    "formatters": {
        "json": {
            "()": "ipa.core.logging.RedactingJsonFormatter",
            "fmt": "%(asctime)s %(levelname)s %(name)s %(message)s %(request_id)s %(school_id)s",
            "rename_fields": {"asctime": "ts", "levelname": "level", "name": "logger"},
        },
        "text": {
            "()": "ipa.core.logging.RedactingTextFormatter",
            "format": "%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s",
        },
    },
    "handlers": {
        "stdout": {
            "class": "logging.StreamHandler",
            "formatter": "json" if ENV.LOG_FORMAT == "json" else "text",
            "filters": ["request_context", "redact"],
        }
    },
    "root": {"handlers": ["stdout"], "level": ENV.LOG_LEVEL},
    "loggers": {
        # Never log SQL parameters (they contain personal data).
        "django.db.backends": {"level": "WARNING", "propagate": True},
        "django.security": {"level": "WARNING", "propagate": True},
    },
}

NINJA_PAGINATION_MAX_LIMIT = 200
