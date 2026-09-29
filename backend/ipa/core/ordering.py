"""Human-friendly ordering that does not depend on the database's default collation.

A database created with the ``C`` locale sorts by code point ("Tomàs" before "Èric").
The ICU root collation (``und-x-icu``, built into PostgreSQL with ICU, including Supabase)
sorts accented names the way Catalan and Spanish readers expect.
"""

from __future__ import annotations

from django.db.models import F
from django.db.models.expressions import OrderBy
from django.db.models.functions import Collate

TEXT_COLLATION = "und-x-icu"


def by_text(field: str, *, descending: bool = False) -> OrderBy:
    """Order by a text column using the ICU root collation."""
    expression = Collate(F(field), TEXT_COLLATION)
    return expression.desc() if descending else expression.asc()
