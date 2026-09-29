from __future__ import annotations

import uuid

from django.contrib.auth.base_user import AbstractBaseUser
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models.functions import Lower
from django.utils.crypto import salted_hmac

from ipa.core.models import SchoolScopedManager, SchoolScopedModel


class UserManager(SchoolScopedManager["User"]):
    """School-scoped manager that also satisfies Django's user-manager contract."""

    use_in_migrations = False

    @staticmethod
    def normalize_email(email: str) -> str:
        return email.strip().lower()

    def get_by_natural_key(self, username: str | None) -> User:
        return self.get(email=self.normalize_email(username or ""))


class User(SchoolScopedModel, AbstractBaseUser):
    """A person belonging to one school. Passwords are only ever set by the user themself."""

    class Status(models.TextChoices):
        INVITED = "INVITED"
        ACTIVE = "ACTIVE"
        DEACTIVATED = "DEACTIVATED"

    email = models.CharField(max_length=254)
    full_name = models.CharField(max_length=200)
    # IDALU: the student's identifier in the Catalan education administration (optional).
    idalu = models.CharField(max_length=40, blank=True, default="")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.INVITED)
    preferred_language = models.CharField(max_length=8, blank=True, default="")
    # Rotating this invalidates every existing session of the user (see get_session_auth_hash).
    security_stamp = models.UUIDField(default=uuid.uuid4)
    activated_at = models.DateTimeField(null=True, blank=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)
    # Reserved for future SSO (OIDC subject identifier); unused in v1.
    external_subject = models.CharField(max_length=255, blank=True, default="")

    roles = models.ManyToManyField("accounts.Role", through="accounts.UserRole", related_name="+")

    objects = UserManager()  # type: ignore[misc]  # specialised school-scoped manager

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        db_table = "ipa_user"
        base_manager_name = "unscoped"
        ordering = ["full_name"]
        constraints = [
            models.UniqueConstraint(fields=["school", "email"], name="user_unique_email"),
            models.UniqueConstraint(
                fields=["school", "idalu"], condition=~models.Q(idalu=""), name="user_unique_idalu"
            ),
            models.CheckConstraint(
                condition=models.Q(email=Lower("email")), name="user_email_lowercase"
            ),
        ]

    def __str__(self) -> str:
        return str(self.id)

    # Django's auth machinery reads ``is_active``; only ACTIVE users can authenticate.
    @property
    def is_active(self) -> bool:  # type: ignore[override]
        return self.status == self.Status.ACTIVE

    def rotate_security_stamp(self) -> None:
        self.security_stamp = uuid.uuid4()

    def _get_session_auth_hash(self, secret: str | None = None) -> str:
        key_salt = "ipa.accounts.User.get_session_auth_hash"
        return salted_hmac(
            key_salt,
            f"{self.password}:{self.security_stamp}",
            secret=secret,
            algorithm="sha256",
        ).hexdigest()


class Role(SchoolScopedModel):
    """A school-defined bundle of permission codes (see ipa.core.permissions)."""

    code = models.CharField(max_length=40)
    name = models.CharField(max_length=100)
    permissions = ArrayField(models.CharField(max_length=64), default=list, blank=True)
    is_system = models.BooleanField(default=False)

    class Meta:
        db_table = "ipa_role"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["school", "code"], name="role_unique_code"),
        ]

    def __str__(self) -> str:
        return self.code


class UserRole(SchoolScopedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="user_roles")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_roles")

    class Meta:
        db_table = "ipa_user_role"
        constraints = [
            models.UniqueConstraint(fields=["user", "role"], name="user_role_unique"),
        ]


class AccountToken(SchoolScopedModel):
    """Single-use activation / password-reset token. Only the SHA-256 hash is stored."""

    class Purpose(models.TextChoices):
        ACTIVATION = "ACTIVATION"
        PASSWORD_RESET = "PASSWORD_RESET"  # noqa: S105 - enum label, not a secret

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="account_tokens")
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        db_table = "ipa_account_token"
        indexes = [models.Index(fields=["user", "purpose"])]
