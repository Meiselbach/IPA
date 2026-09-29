from __future__ import annotations

import time
import uuid

from django.contrib.auth import authenticate, update_session_auth_hash
from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.db import IntegrityError, transaction
from django.http import HttpRequest
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from ninja import Query, Router, Status

from ipa.accounts import imports, selectors, services
from ipa.accounts.models import AccountToken, Role, User, UserManager
from ipa.accounts.schemas import (
    ChangePasswordIn,
    ForgotPasswordIn,
    ImportIn,
    ImportResultOut,
    LoginIn,
    MeOut,
    PreferencesIn,
    RoleIdsIn,
    RoleIn,
    RoleOut,
    RolePatch,
    SetPasswordWithTokenIn,
    SpaceIdsIn,
    TokenIn,
    TokenInfoOut,
    UserDetailOut,
    UserInviteIn,
    UserListOut,
    UserPatch,
)
from ipa.audit import services as audit
from ipa.core import throttle
from ipa.core.errors import BusinessRuleViolation, Conflict, Forbidden
from ipa.core.middleware import SESSION_AUTH_AT_KEY, SESSION_SCHOOL_KEY
from ipa.core.permissions import ALL_PERMISSIONS, Perm
from ipa.core.schemas import ERRORS, OkOut, Page, PageParams, paginate
from ipa.core.security import (
    Principal,
    client_ip,
    enforce_csrf,
    load_principal,
    principal,
    public,
    requires,
)
from ipa.core.tenancy import activate_school, require_school_id
from ipa.schools.models import School

auth_router = Router()
users_router = Router()
roles_router = Router()


def _error(code: str, message: str) -> dict[str, object]:
    return {"error": {"code": code, "message": message, "params": {}}}


def _me(caller: Principal) -> dict[str, object]:
    school = School.objects.get(pk=caller.school_id)
    user = caller.user
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "preferred_language": user.preferred_language,
        "school": {
            "id": school.id,
            "slug": school.slug,
            "name": school.name,
            "primary_color": school.primary_color,
            "timezone": school.timezone,
            "default_language": school.default_language,
        },
        "roles": sorted(caller.role_codes),
        "permissions": sorted(caller.permissions),
    }


def _active_school(slug: str) -> School | None:
    return School.objects.filter(slug=slug, status=School.Status.ACTIVE).first()


# ============================================================================ auth


@auth_router.get("/csrf", response={200: OkOut}, auth=None)
@public
def csrf(request: HttpRequest) -> OkOut:
    """Sets the CSRF cookie that the SPA echoes in the X-CSRFToken header."""
    get_token(request)
    return OkOut()


@auth_router.post("/login", response={200: MeOut, **ERRORS}, auth=None)
@public
def login(request: HttpRequest, payload: LoginIn) -> object:
    enforce_csrf(request)
    ip_key = throttle.bucket_key("login-ip", client_ip(request) or "unknown")
    if throttle.is_locked(ip_key):
        return Status(429, _error("auth.too_many_attempts", "Too many attempts, try again later"))

    school = _active_school(payload.school)
    if school is None:
        throttle.register_failure(ip_key, throttle.IP_LIMIT)
        audit.record(
            "auth.login_failed",
            request=request,
            outcome="failure",
            metadata={"reason": "unknown_school"},
        )
        return Status(401, _error("auth.invalid_credentials", "Invalid credentials"))

    activate_school(school.id)
    email = UserManager.normalize_email(payload.email)
    account_key = throttle.bucket_key("login", f"{school.id}:{email}")
    if throttle.is_locked(account_key):
        audit.record("auth.login_blocked", request=request, outcome="failure")
        return Status(429, _error("auth.too_many_attempts", "Too many attempts, try again later"))

    user = authenticate(request, email=email, password=payload.password)
    if user is None:
        locked = throttle.register_failure(account_key, throttle.login_limit())
        throttle.register_failure(ip_key, throttle.IP_LIMIT)
        audit.record(
            "auth.login_failed", request=request, outcome="failure", metadata={"locked": locked}
        )
        return Status(401, _error("auth.invalid_credentials", "Invalid credentials"))

    throttle.clear(account_key)
    django_login(request, user)  # new session key (prevents fixation), rotates CSRF token
    request.session[SESSION_SCHOOL_KEY] = str(school.id)
    request.session[SESSION_AUTH_AT_KEY] = time.time()
    audit.record(
        "auth.login_succeeded",
        request=request,
        actor_id=user.id,
        target_type="user",
        target_id=user.id,
    )
    return Status(200, _me(load_principal(user)))


@auth_router.post("/logout", response={200: OkOut, **ERRORS})
@requires()
def logout(request: HttpRequest) -> OkOut:
    audit.record("auth.logout", request=request)
    django_logout(request)
    return OkOut()


@auth_router.get("/me", response={200: MeOut, **ERRORS})
@requires()
def me(request: HttpRequest) -> dict[str, object]:
    return _me(principal(request))


@auth_router.patch("/me", response={200: MeOut, **ERRORS})
@requires()
def update_me(request: HttpRequest, payload: PreferencesIn) -> dict[str, object]:
    caller = principal(request)
    caller.user.preferred_language = payload.preferred_language
    caller.user.save(update_fields=["preferred_language", "updated_at"])
    return _me(caller)


@auth_router.post("/password/change", response={200: OkOut, **ERRORS})
@requires()
def change_password(request: HttpRequest, payload: ChangePasswordIn) -> OkOut:
    user = principal(request).user
    services.change_password(user, payload.current_password, payload.new_password)
    update_session_auth_hash(request, user)  # keep this session, invalidate the others
    return OkOut()


@auth_router.post("/sessions/revoke-others", response={200: OkOut, **ERRORS})
@requires()
def revoke_other_sessions(request: HttpRequest) -> OkOut:
    user = principal(request).user
    services.revoke_other_sessions(user)
    update_session_auth_hash(request, user)
    return OkOut()


@auth_router.post("/password/forgot", response={202: OkOut, **ERRORS}, auth=None)
@public
def forgot_password(request: HttpRequest, payload: ForgotPasswordIn) -> Status:
    """Always answers 202 with the same body: the response never reveals if an email exists."""
    enforce_csrf(request)
    school = _active_school(payload.school)
    ip_key = throttle.bucket_key("forgot-ip", client_ip(request) or "unknown")
    if school is None or throttle.is_locked(ip_key):
        return Status(202, OkOut())
    activate_school(school.id)
    email = UserManager.normalize_email(payload.email)
    target_key = throttle.bucket_key("forgot", f"{school.id}:{email}")
    throttle.register_failure(ip_key, throttle.IP_LIMIT)
    if not throttle.is_locked(target_key):
        throttle.register_failure(target_key, throttle.EMAIL_REQUEST_LIMIT)
        services.request_password_reset(email, school=school)
    return Status(202, OkOut())


def _school_for_token(slug: str) -> School:
    school = _active_school(slug)
    if school is None:
        raise BusinessRuleViolation("token.invalid", "The link is invalid or has expired")
    activate_school(school.id)
    return school


@auth_router.post("/password/reset", response={200: OkOut, **ERRORS}, auth=None)
@public
def reset_password(request: HttpRequest, payload: SetPasswordWithTokenIn) -> OkOut:
    enforce_csrf(request)
    _school_for_token(payload.school)
    services.reset_password(payload.token, payload.new_password)
    return OkOut()


@auth_router.post("/activation/check", response={200: TokenInfoOut, **ERRORS}, auth=None)
@public
def check_activation(request: HttpRequest, payload: TokenIn) -> TokenInfoOut:
    enforce_csrf(request)
    school = _active_school(payload.school)
    if school is None:
        return TokenInfoOut(valid=False)
    activate_school(school.id)
    token = services.peek_token(payload.token, AccountToken.Purpose.ACTIVATION)
    if token is None or token.user.status != User.Status.INVITED:
        return TokenInfoOut(valid=False)
    return TokenInfoOut(valid=True, full_name=token.user.full_name)


@auth_router.post("/activation", response={200: OkOut, **ERRORS}, auth=None)
@public
def activate(request: HttpRequest, payload: SetPasswordWithTokenIn) -> OkOut:
    enforce_csrf(request)
    _school_for_token(payload.school)
    services.activate_account(payload.token, payload.new_password)
    return OkOut()


# ============================================================================ users


def _user(user_id: uuid.UUID) -> User:
    return get_object_or_404(selectors.users_with_details(), pk=user_id)


def _school() -> School:
    return School.objects.get(pk=require_school_id())


@users_router.get("", response={200: Page[UserListOut], **ERRORS})
@requires(Perm.USERS_VIEW)
def list_users(
    request: HttpRequest,
    page: Query[PageParams],
    search: str | None = None,
    role: str | None = None,
    status: str | None = None,
    group_id: uuid.UUID | None = None,
) -> dict[str, object]:
    qs = selectors.search_users(search=search, role=role, status=status, group_id=group_id)
    result = paginate(qs, page)
    result["items"] = [selectors.user_payload(u) for u in result["items"]]  # type: ignore[attr-defined]
    return result


@users_router.get("/{uuid:user_id}", response={200: UserDetailOut, **ERRORS})
@requires(Perm.USERS_VIEW)
def get_user(request: HttpRequest, user_id: uuid.UUID) -> dict[str, object]:
    user = _user(user_id)
    audit.record("user.viewed", request=request, target_type="user", target_id=user.id)
    return selectors.user_payload(user, detail=True)


@users_router.post("", response={201: UserDetailOut, **ERRORS})
@requires(Perm.USERS_MANAGE)
def invite_user(request: HttpRequest, payload: UserInviteIn) -> Status:
    from ipa.academics import services as academics_services
    from ipa.spaces import services as spaces_services

    actor = principal(request).user
    user = services.invite_user(
        actor=actor,
        school=_school(),
        email=payload.email,
        full_name=payload.full_name,
        role_ids=payload.role_ids,
        send_email=payload.send_invitation,
    )
    if payload.idalu.strip():
        academics_services.update_student(user, {"idalu": payload.idalu}, actor=actor)
    if payload.group_id:
        academics_services.add_students_to_group(payload.group_id, [user.id], actor=actor)
    if payload.space_ids:
        spaces_services.set_teacher_spaces(user, payload.space_ids, actor=actor)
    return Status(201, selectors.user_payload(_user(user.id), detail=True))


@users_router.patch("/{uuid:user_id}", response={200: UserDetailOut, **ERRORS})
@requires(Perm.USERS_MANAGE)
def update_user(request: HttpRequest, user_id: uuid.UUID, payload: UserPatch) -> dict[str, object]:
    user = _user(user_id)
    changed: list[str] = []
    if payload.full_name is not None and payload.full_name.strip() != user.full_name:
        user.full_name = payload.full_name.strip()
        changed.append("full_name")
    if payload.email is not None:
        email = UserManager.normalize_email(payload.email)
        if email != user.email:
            if User.objects.filter(email=email).exclude(pk=user.pk).exists():
                raise Conflict("user.email_taken", "A user with this email already exists")
            user.email = email
            user.rotate_security_stamp()
            changed.extend(["email", "security_stamp"])
    if payload.idalu is not None and payload.idalu.strip() != user.idalu:
        user.idalu = payload.idalu.strip()
        changed.append("idalu")
    if changed:
        try:
            with transaction.atomic():
                user.save(update_fields=[*changed, "updated_at"])
        except IntegrityError:
            raise Conflict("user.idalu_taken", "Another student has this IDALU") from None
        audit.record(
            "user.updated",
            request=request,
            target_type="user",
            target_id=user.id,
            metadata={"fields": changed},
        )
    return selectors.user_payload(_user(user.id), detail=True)


@users_router.put("/{uuid:user_id}/roles", response={200: UserDetailOut, **ERRORS})
@requires(Perm.USERS_MANAGE)
def set_roles(request: HttpRequest, user_id: uuid.UUID, payload: RoleIdsIn) -> dict[str, object]:
    user = _user(user_id)
    services.set_user_roles(user, payload.role_ids, actor=principal(request).user)
    return selectors.user_payload(_user(user.id), detail=True)


@users_router.put("/{uuid:user_id}/spaces", response={200: UserDetailOut, **ERRORS})
@requires(Perm.USERS_MANAGE)
def set_spaces(request: HttpRequest, user_id: uuid.UUID, payload: SpaceIdsIn) -> dict[str, object]:
    from ipa.spaces import services as spaces_services

    user = _user(user_id)
    spaces_services.set_teacher_spaces(user, payload.space_ids, actor=principal(request).user)
    return selectors.user_payload(_user(user.id), detail=True)


@users_router.post("/{uuid:user_id}/deactivate", response={200: UserDetailOut, **ERRORS})
@requires(Perm.USERS_MANAGE)
def deactivate(request: HttpRequest, user_id: uuid.UUID) -> dict[str, object]:
    services.deactivate_user(_user(user_id), actor=principal(request).user)
    return selectors.user_payload(_user(user_id), detail=True)


@users_router.post("/{uuid:user_id}/reactivate", response={200: UserDetailOut, **ERRORS})
@requires(Perm.USERS_MANAGE)
def reactivate(request: HttpRequest, user_id: uuid.UUID) -> dict[str, object]:
    services.reactivate_user(_user(user_id), actor=principal(request).user, school=_school())
    return selectors.user_payload(_user(user_id), detail=True)


@users_router.post("/{uuid:user_id}/resend-invitation", response={200: OkOut, **ERRORS})
@requires(Perm.USERS_MANAGE)
def resend_invitation(request: HttpRequest, user_id: uuid.UUID) -> OkOut:
    services.resend_invitation(_user(user_id), actor=principal(request).user, school=_school())
    return OkOut()


@users_router.post("/{uuid:user_id}/send-password-reset", response={200: OkOut, **ERRORS})
@requires(Perm.USERS_MANAGE)
def send_password_reset(request: HttpRequest, user_id: uuid.UUID) -> OkOut:
    """The administrator triggers the email; the user alone chooses the new password."""
    user = _user(user_id)
    if user.status != User.Status.ACTIVE:
        raise BusinessRuleViolation("user.not_active", "Only active users can reset a password")
    actor = principal(request).user
    services.send_password_reset(user, school=_school(), created_by=actor)
    audit.record("user.password_reset_sent", request=request, target_type="user", target_id=user.id)
    return OkOut()


@users_router.post("/import", response={200: ImportResultOut, **ERRORS})
@requires(Perm.USERS_MANAGE)
def import_users(request: HttpRequest, payload: ImportIn) -> dict[str, object]:
    return imports.import_users_csv(
        payload.csv,
        dry_run=payload.dry_run,
        send_invitations=payload.send_invitations,
        actor=principal(request).user,
        school=_school(),
    )


# ============================================================================ roles


@roles_router.get("", response={200: list[RoleOut], **ERRORS})
@requires(Perm.USERS_VIEW, Perm.ROLES_MANAGE)
def list_roles(request: HttpRequest) -> list[Role]:
    return list(Role.objects.all())


@roles_router.get("/permissions", response={200: list[str], **ERRORS})
@requires(Perm.ROLES_MANAGE)
def list_permissions(request: HttpRequest) -> list[str]:
    return sorted(ALL_PERMISSIONS)


def _check_permissions(codes: list[str]) -> list[str]:
    unknown = sorted(set(codes) - ALL_PERMISSIONS)
    if unknown:
        raise BusinessRuleViolation("role.unknown_permissions", params={"codes": unknown})
    return sorted(set(codes))


@roles_router.post("", response={201: RoleOut, **ERRORS})
@requires(Perm.ROLES_MANAGE)
def create_role(request: HttpRequest, payload: RoleIn) -> Status:
    if Role.objects.filter(code=payload.code).exists():
        raise Conflict("role.duplicate_code")
    role = Role.objects.create(
        code=payload.code, name=payload.name, permissions=_check_permissions(payload.permissions)
    )
    audit.record(
        "role.created",
        request=request,
        target_type="role",
        target_id=role.id,
        metadata={"permissions": role.permissions},
    )
    return Status(201, role)


def _custom_role(role_id: uuid.UUID) -> Role:
    role = get_object_or_404(Role.objects, pk=role_id)
    if role.is_system:
        raise Forbidden("role.system_immutable", "System roles cannot be changed")
    return role


@roles_router.patch("/{uuid:role_id}", response={200: RoleOut, **ERRORS})
@requires(Perm.ROLES_MANAGE)
def update_role(request: HttpRequest, role_id: uuid.UUID, payload: RolePatch) -> Role:
    role = _custom_role(role_id)
    if payload.name is not None:
        role.name = payload.name
    if payload.permissions is not None:
        role.permissions = _check_permissions(payload.permissions)
    role.save()
    audit.record(
        "role.updated",
        request=request,
        target_type="role",
        target_id=role.id,
        metadata={"permissions": role.permissions},
    )
    return role


@roles_router.delete("/{uuid:role_id}", response={200: OkOut, **ERRORS})
@requires(Perm.ROLES_MANAGE)
def delete_role(request: HttpRequest, role_id: uuid.UUID) -> OkOut:
    role = _custom_role(role_id)
    if role.user_roles.exists():
        raise Conflict("role.in_use", "Remove the role from its users first")
    role.delete()
    audit.record("role.deleted", request=request, target_type="role", target_id=role_id)
    return OkOut()
