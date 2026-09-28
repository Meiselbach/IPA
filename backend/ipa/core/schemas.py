from __future__ import annotations

import uuid
from typing import Generic, TypeVar

from django.db.models import QuerySet
from ninja import Schema
from pydantic import Field

T = TypeVar("T")

MAX_PAGE_SIZE = 200


class ErrorBody(Schema):
    code: str
    message: str
    params: dict[str, object] = Field(default_factory=dict)


class ErrorOut(Schema):
    error: ErrorBody


class PageParams(Schema):
    limit: int = Field(50, ge=1, le=MAX_PAGE_SIZE)
    offset: int = Field(0, ge=0, le=1_000_000)


class Page(Schema, Generic[T]):
    items: list[T]
    count: int
    limit: int
    offset: int


def paginate(queryset: QuerySet, params: PageParams) -> dict[str, object]:
    count = queryset.count()
    items = list(queryset[params.offset : params.offset + params.limit])
    return {"items": items, "count": count, "limit": params.limit, "offset": params.offset}


class Ref(Schema):
    """Minimal reference to another object."""

    id: uuid.UUID
    name: str


class PersonRef(Schema):
    id: uuid.UUID
    full_name: str


class OkOut(Schema):
    ok: bool = True


ERRORS = {
    400: ErrorOut,
    401: ErrorOut,
    403: ErrorOut,
    404: ErrorOut,
    409: ErrorOut,
    422: ErrorOut,
    429: ErrorOut,
}
