"""Shared input validators."""

from __future__ import annotations

from typing import Annotated

from django.conf import settings
from email_validator import EmailNotValidError, validate_email
from pydantic import AfterValidator

from config.env import Environment

SYNTHETIC_ENVIRONMENTS = {Environment.LOCAL, Environment.TEST, Environment.DEMO}


def normalize_email_address(value: str) -> str:
    """Validate syntax (no DNS lookups) and normalise to lower case.

    The reserved ``.test`` domain (RFC 2606) is accepted only in local, test and demo
    environments, where all identities are synthetic.
    """
    try:
        result = validate_email(
            value.strip(),
            check_deliverability=False,
            test_environment=settings.IPA_ENV in SYNTHETIC_ENVIRONMENTS,
        )
    except EmailNotValidError:
        raise ValueError("invalid email address") from None
    return result.normalized.lower()


SchoolEmail = Annotated[str, AfterValidator(normalize_email_address)]
