"""Test settings: the real configuration, forced into test mode.

Values from backend/.env (or CI environment variables) still provide DATABASE_URL and
DB_SESSION_ROLE, so API tests run under the least-privilege role with RLS active.
"""

import os

os.environ["IPA_ENV"] = "test"
os.environ["EMAIL_MODE"] = "memory"
os.environ["MIGRATION_DATABASE_URL"] = ""  # tests use a single (owner) connection
os.environ.setdefault("LOG_LEVEL", "WARNING")
os.environ.setdefault("LOG_FORMAT", "text")

from config.settings import *  # noqa: F403

# Fast hashing for fixtures; production hashing is asserted in tests/test_config.py.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
    "django.contrib.auth.hashers.Argon2PasswordHasher",
]

STATIC_ROOT.mkdir(parents=True, exist_ok=True)  # noqa: F405 - avoids WhiteNoise warnings
