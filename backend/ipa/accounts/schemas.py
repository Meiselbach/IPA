from __future__ import annotations

import datetime as dt
import uuid
from typing import Annotated

from ninja import Schema
from pydantic import Field, StringConstraints

from ipa.core.schemas import Ref
from ipa.core.validators import SchoolEmail

SchoolSlug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{1,48}[a-z0-9]$")]
Password = Annotated[str, StringConstraints(min_length=1, max_length=256)]
Token = Annotated[str, StringConstraints(min_length=20, max_length=200)]
Language = Annotated[str, StringConstraints(pattern=r"^(ca|es|en)$")]


class LoginIn(Schema):
    school: SchoolSlug
    email: Annotated[str, StringConstraints(min_length=3, max_length=254)]
    password: Password


class ForgotPasswordIn(Schema):
    school: SchoolSlug
    email: Annotated[str, StringConstraints(min_length=3, max_length=254)]


class TokenIn(Schema):
    school: SchoolSlug
    token: Token


class SetPasswordWithTokenIn(TokenIn):
    new_password: Password


class ChangePasswordIn(Schema):
    current_password: Password
    new_password: Password


class PreferencesIn(Schema):
    preferred_language: Language | Annotated[str, StringConstraints(max_length=0)]


class TokenInfoOut(Schema):
    valid: bool
    full_name: str | None = None


class RoleOut(Schema):
    id: uuid.UUID
    code: str
    name: str
    permissions: list[str]
    is_system: bool


class RoleIn(Schema):
    code: Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{1,39}$")]
    name: str = Field(min_length=1, max_length=100)
    permissions: list[str] = Field(default_factory=list, max_length=100)


class RolePatch(Schema):
    name: str | None = Field(None, min_length=1, max_length=100)
    permissions: list[str] | None = Field(None, max_length=100)


class MeSchoolOut(Schema):
    id: uuid.UUID
    slug: str
    name: str
    primary_color: str
    timezone: str
    default_language: str


class MeOut(Schema):
    id: uuid.UUID
    email: str
    full_name: str
    preferred_language: str
    school: MeSchoolOut
    roles: list[str]
    permissions: list[str]


class UserGroupOut(Schema):
    id: uuid.UUID
    name: str
    academic_year: Ref


class UserListOut(Schema):
    id: uuid.UUID
    email: str
    full_name: str
    idalu: str
    status: str
    roles: list[Ref]
    groups: list[UserGroupOut]
    last_login: dt.datetime | None
    created_at: dt.datetime


class UserDetailOut(UserListOut):
    activated_at: dt.datetime | None
    deactivated_at: dt.datetime | None
    spaces: list[Ref]


class UserInviteIn(Schema):
    email: SchoolEmail
    full_name: str = Field(min_length=2, max_length=200)
    role_ids: list[uuid.UUID] = Field(min_length=1, max_length=10)
    idalu: str = Field("", max_length=40)
    group_id: uuid.UUID | None = None
    space_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    send_invitation: bool = True


class UserPatch(Schema):
    full_name: str | None = Field(None, min_length=2, max_length=200)
    email: SchoolEmail | None = None
    idalu: str | None = Field(None, max_length=40)


class RoleIdsIn(Schema):
    role_ids: list[uuid.UUID] = Field(min_length=1, max_length=10)


class SpaceIdsIn(Schema):
    space_ids: list[uuid.UUID] = Field(max_length=200)


class ImportIn(Schema):
    csv: str = Field(min_length=1, max_length=500_000)
    dry_run: bool = True
    send_invitations: bool = True


class ImportRowOut(Schema):
    line: int
    email: str
    full_name: str
    role: str
    group: str
    status: str  # "ok" | "error" | "created"
    errors: list[str]


class ImportResultOut(Schema):
    dry_run: bool
    created: int
    rows: list[ImportRowOut]
