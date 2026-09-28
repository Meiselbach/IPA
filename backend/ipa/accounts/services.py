"""Account lifecycle: invitation, activation, login, password change/reset, deactivation.

Business rules live here (not in the API layer). All functions run inside the request's
school context; RLS guarantees they cannot touch another school's rows.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from collections.abc import Iterable
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from ipa.accounts.emails import OutgoingEmail, render, send_after_commit
from ipa.accounts.models import AccountToken, Role, User, UserManager, UserRole
from ipa.audit import services as audit
from ipa.core.errors import BusinessRuleViolation, Conflict, NotFound
from ipa.core.permissions import ROLE_TEMPLATES, RoleTemplate
from ipa.schools.models import School


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _token_ttl(purpose: str) -> timedelta:
    if purpose == AccountToken.Purpose.ACTIVATION:
        return timedelta(hours=settings.IPA_ACTIVATION_TOKEN_HOURS)
    return timedelta(minutes=settings.IPA_RESET_TOKEN_MINUTES)


def issue_token(user: User, purpose: str, *, created_by: User | None = None) -> str:
    """Create a single-use token; previous unused tokens of the same purpose are revoked."""
    now = timezone.now()
    AccountToken.objects.filter(user=user, purpose=purpose, used_at__isnull=True).update(
        used_at=now
    )
    raw = secrets.token_urlsafe(32)
    AccountToken.objects.create(
        user=user,
        purpose=purpose,
        token_hash=hash_token(raw),
        expires_at=now + _token_ttl(purpose),
        created_by=created_by,
    )
    return raw


def consume_token(raw: str, purpose: str) -> AccountToken:
    token = (
        AccountToken.objects.select_for_update()
        .select_related("user")
        .filter(token_hash=hash_token(raw), purpose=purpose)
        .first()
    )
    if token is None or token.used_at is not None or token.expires_at <= timezone.now():
        raise BusinessRuleViolation("token.invalid", "The link is invalid or has expired")
    return token


def peek_token(raw: str, purpose: str) -> AccountToken | None:
    token = (
        AccountToken.objects.select_related("user")
        .filter(token_hash=hash_token(raw), purpose=purpose)
        .first()
    )
    if token is None or token.used_at is not None or token.expires_at <= timezone.now():
        return None
    return token


def validate_new_password(password: str, user: User) -> None:
    try:
        password_validation.validate_password(password, user)
    except ValidationError as error:
        problems = [
            {"code": item.code or "invalid", "params": dict(item.params or {})}
            for item in error.error_list
        ]
        raise BusinessRuleViolation(
            "password.invalid",
            "The password does not meet the requirements",
            params={"problems": problems},
        ) from None


def _link(school: School, path: str, raw_token: str) -> str:
    # The token travels in the URL fragment: browsers never send it to servers or proxies.
    return f"{settings.PUBLIC_BASE_URL}/{school.slug}/{path}#token={raw_token}"


def _language(user: User, school: School) -> str:
    return user.preferred_language or school.default_language or "ca"


def send_activation(user: User, *, created_by: User | None, school: School) -> None:
    raw = issue_token(user, AccountToken.Purpose.ACTIVATION, created_by=created_by)
    subject, body = render(
        "activation",
        _language(user, school),
        school=school.name,
        name=user.full_name,
        hours=settings.IPA_ACTIVATION_TOKEN_HOURS,
        link=_link(school, "activate", raw),
    )
    send_after_commit(OutgoingEmail(to=user.email, subject=subject, body=body))


def send_password_reset(user: User, *, school: School, created_by: User | None = None) -> None:
    raw = issue_token(user, AccountToken.Purpose.PASSWORD_RESET, created_by=created_by)
    subject, body = render(
        "password_reset",
        _language(user, school),
        school=school.name,
        name=user.full_name,
        minutes=settings.IPA_RESET_TOKEN_MINUTES,
        link=_link(school, "reset-password", raw),
    )
    send_after_commit(OutgoingEmail(to=user.email, subject=subject, body=body))


# ---------------------------------------------------------------------- roles


def seed_system_roles() -> dict[str, Role]:
    """Create/refresh the system roles of the active school from the code templates."""
    roles: dict[str, Role] = {}
    for template, spec in ROLE_TEMPLATES.items():
        role, _ = Role.objects.update_or_create(
            code=template.value,
            defaults={
                "name": spec["name"],
                "permissions": [str(p) for p in spec["permissions"]],  # type: ignore[attr-defined]
                "is_system": True,
            },
        )
        roles[template.value] = role
    return roles


def _roles_by_id(role_ids: Iterable[uuid.UUID]) -> list[Role]:
    ids = set(role_ids)
    roles = list(Role.objects.filter(id__in=ids))
    if len(roles) != len(ids):
        raise NotFound("role.not_found", "Unknown role")
    return roles


def set_user_roles(user: User, role_ids: Iterable[uuid.UUID], *, actor: User | None) -> list[Role]:
    roles = _roles_by_id(role_ids)
    if actor is not None and user.id == actor.id:
        current = set(user.user_roles.values_list("role__code", flat=True))
        new = {r.code for r in roles}
        if RoleTemplate.SCHOOL_ADMIN.value in current - new:
            raise BusinessRuleViolation("role.cannot_remove_own_admin")
    before = sorted(user.user_roles.values_list("role__code", flat=True))
    UserRole.objects.filter(user=user).exclude(role__in=roles).delete()
    existing = set(UserRole.objects.filter(user=user).values_list("role_id", flat=True))
    UserRole.objects.bulk_create(
        [UserRole(user=user, role=role) for role in roles if role.id not in existing]
    )
    audit.record(
        "user.roles_changed",
        actor_id=actor.id if actor else None,
        target_type="user",
        target_id=user.id,
        metadata={"before": before, "after": sorted(r.code for r in roles)},
    )
    return roles


# ---------------------------------------------------------------------- lifecycle


@transaction.atomic
def invite_user(
    *,
    actor: User | None,
    school: School,
    email: str,
    full_name: str,
    role_ids: Iterable[uuid.UUID],
    send_email: bool = True,
) -> User:
    normalized = UserManager.normalize_email(email)
    if User.objects.filter(email=normalized).exists():
        raise Conflict("user.email_taken", "A user with this email already exists")
    user = User(email=normalized, full_name=full_name.strip(), status=User.Status.INVITED)
    user.set_unusable_password()
    try:
        with transaction.atomic():
            user.save()
    except IntegrityError:
        raise Conflict("user.email_taken", "A user with this email already exists") from None
    set_user_roles(user, role_ids, actor=actor)
    audit.record(
        "user.invited", actor_id=actor.id if actor else None, target_type="user", target_id=user.id
    )
    if send_email:
        send_activation(user, created_by=actor, school=school)
    return user


def resend_invitation(user: User, *, actor: User, school: School) -> None:
    if user.status != User.Status.INVITED:
        raise BusinessRuleViolation("user.not_invited", "The user has already activated")
    send_activation(user, created_by=actor, school=school)
    audit.record("user.invitation_resent", actor_id=actor.id, target_type="user", target_id=user.id)


@transaction.atomic
def activate_account(raw_token: str, new_password: str) -> User:
    token = consume_token(raw_token, AccountToken.Purpose.ACTIVATION)
    user = User.objects.select_for_update().get(pk=token.user_id)
    if user.status != User.Status.INVITED:
        raise BusinessRuleViolation("token.invalid", "The link is invalid or has expired")
    validate_new_password(new_password, user)
    user.set_password(new_password)
    user.status = User.Status.ACTIVE
    user.activated_at = timezone.now()
    user.rotate_security_stamp()
    user.save()
    token.used_at = timezone.now()
    token.save(update_fields=["used_at", "updated_at"])
    audit.record("auth.account_activated", actor_id=user.id, target_type="user", target_id=user.id)
    return user


def request_password_reset(email: str, *, school: School) -> None:
    """Always behaves the same from the outside, whether or not the email exists."""
    user = User.objects.filter(email=UserManager.normalize_email(email)).first()
    if user is None or user.status == User.Status.DEACTIVATED:
        audit.record("auth.password_reset_requested", outcome="ignored")
        return
    if user.status == User.Status.INVITED:
        send_activation(user, created_by=None, school=school)
    else:
        send_password_reset(user, school=school)
    audit.record(
        "auth.password_reset_requested", actor_id=user.id, target_type="user", target_id=user.id
    )


@transaction.atomic
def reset_password(raw_token: str, new_password: str) -> User:
    token = consume_token(raw_token, AccountToken.Purpose.PASSWORD_RESET)
    user = User.objects.select_for_update().get(pk=token.user_id)
    if user.status != User.Status.ACTIVE:
        raise BusinessRuleViolation("token.invalid", "The link is invalid or has expired")
    validate_new_password(new_password, user)
    user.set_password(new_password)
    user.rotate_security_stamp()  # signs out every existing session
    user.save()
    token.used_at = timezone.now()
    token.save(update_fields=["used_at", "updated_at"])
    audit.record("auth.password_reset", actor_id=user.id, target_type="user", target_id=user.id)
    return user


@transaction.atomic
def change_password(user: User, current_password: str, new_password: str) -> None:
    if not user.check_password(current_password):
        raise BusinessRuleViolation("password.current_incorrect", "Current password is incorrect")
    validate_new_password(new_password, user)
    user.set_password(new_password)
    user.rotate_security_stamp()
    user.save()
    audit.record("auth.password_changed", actor_id=user.id, target_type="user", target_id=user.id)


def revoke_other_sessions(user: User) -> None:
    user.rotate_security_stamp()
    user.save(update_fields=["security_stamp", "updated_at"])
    audit.record("auth.sessions_revoked", actor_id=user.id, target_type="user", target_id=user.id)


@transaction.atomic
def deactivate_user(user: User, *, actor: User) -> None:
    if user.id == actor.id:
        raise BusinessRuleViolation("user.cannot_deactivate_self")
    user.status = User.Status.DEACTIVATED
    user.deactivated_at = timezone.now()
    user.rotate_security_stamp()
    user.save()
    AccountToken.objects.filter(user=user, used_at__isnull=True).update(used_at=timezone.now())
    audit.record("user.deactivated", actor_id=actor.id, target_type="user", target_id=user.id)


@transaction.atomic
def reactivate_user(user: User, *, actor: User, school: School) -> None:
    if user.status != User.Status.DEACTIVATED:
        raise BusinessRuleViolation("user.not_deactivated")
    if user.has_usable_password():
        user.status = User.Status.ACTIVE
    else:
        user.status = User.Status.INVITED
        send_activation(user, created_by=actor, school=school)
    user.deactivated_at = None
    user.save()
    audit.record("user.reactivated", actor_id=actor.id, target_type="user", target_id=user.id)
