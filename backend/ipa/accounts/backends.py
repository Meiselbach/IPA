from __future__ import annotations

import uuid
from typing import Any

from django.contrib.auth.backends import BaseBackend
from django.http import HttpRequest

from ipa.accounts.models import User, UserManager
from ipa.core.tenancy import current_school_id


class SchoolEmailBackend(BaseBackend):
    """Authenticates by (active school context, email, password).

    Users are unique per school, so the school context must be active (set from the login
    form's school slug). Inactive, invited or deactivated users never authenticate.
    """

    def authenticate(  # type: ignore[override]
        self,
        request: HttpRequest | None,
        email: str | None = None,
        password: str | None = None,
        **kwargs: Any,
    ) -> User | None:
        if current_school_id() is None or not email or password is None:
            return None
        user = User.objects.filter(email=UserManager.normalize_email(email)).first()
        if user is None:
            # Run the hasher anyway so response time does not reveal unknown emails.
            User().set_password(password)
            return None
        if user.check_password(password) and user.is_active:
            return user
        return None

    def get_user(self, user_id: Any) -> User | None:
        if current_school_id() is None:
            return None
        try:
            user = User.objects.get(pk=uuid.UUID(str(user_id)))
        except User.DoesNotExist, ValueError:
            return None
        return user if user.is_active else None
