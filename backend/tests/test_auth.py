from __future__ import annotations

import re
import time
from datetime import timedelta

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone

from ipa.accounts.models import AccountToken, User
from ipa.audit.models import AuditEvent
from ipa.core.owner import owner_mode
from ipa.core.tenancy import school_context
from tests.conftest import PASSWORD, ApiClient, SchoolWorld

pytestmark = pytest.mark.django_db


@pytest.fixture
def commits(django_capture_on_commit_callbacks):  # type: ignore[no-untyped-def]
    """Run on-commit callbacks (email delivery) of the wrapped block, like a real commit."""
    return lambda: django_capture_on_commit_callbacks(execute=True)


def login(client: Client, school: str, email: str, password: str) -> object:
    return client.post(
        "/api/v1/auth/login",
        data={"school": school, "email": email, "password": password},
        content_type="application/json",
    )


def test_login_success_sets_hardened_session_cookie(world_a: SchoolWorld) -> None:
    client = Client()
    response = login(client, "escola-a", world_a.admin.email, PASSWORD)
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == world_a.admin.email
    assert "users.manage.all" in body["permissions"]
    cookie = response.cookies["ipa_session"]
    assert cookie["httponly"]
    assert cookie["samesite"] == "Lax"
    assert "access_token" not in body  # no bearer tokens are ever issued


def test_login_failures_are_indistinguishable(world_a: SchoolWorld) -> None:
    client = Client()
    wrong_password = login(client, "escola-a", world_a.admin.email, "wrong-password")
    unknown_user = login(client, "escola-a", "nobody@escola-a.test", "whatever-123")
    unknown_school = login(client, "no-such-school", world_a.admin.email, PASSWORD)
    for response in (wrong_password, unknown_user, unknown_school):
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "auth.invalid_credentials"


def test_login_is_locked_after_repeated_failures(world_a: SchoolWorld) -> None:
    client = Client()
    for _ in range(5):
        assert login(client, "escola-a", world_a.admin.email, "bad-password-1").status_code == 401
    locked = login(client, "escola-a", world_a.admin.email, PASSWORD)
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "auth.too_many_attempts"
    with owner_mode():
        assert AuditEvent.objects.filter(action="auth.login_failed").count() >= 5


def test_login_requires_csrf_token(world_a: SchoolWorld) -> None:
    client = Client(enforce_csrf_checks=True)
    assert login(client, "escola-a", world_a.admin.email, PASSWORD).status_code == 403
    client.get("/api/v1/auth/csrf")
    token = client.cookies["ipa_csrftoken"].value
    response = client.post(
        "/api/v1/auth/login",
        data={"school": "escola-a", "email": world_a.admin.email, "password": PASSWORD},
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 200


def test_authenticated_writes_require_csrf(world_a: SchoolWorld) -> None:
    api = ApiClient(world_a.admin, enforce_csrf=True)
    response = api.post("auth/logout")
    assert response.status_code in (401, 403)


def test_invited_and_deactivated_users_cannot_log_in(world_a: SchoolWorld) -> None:
    client = Client()
    with owner_mode(), school_context(world_a.school.id):
        world_a.teacher.status = User.Status.DEACTIVATED
        world_a.teacher.save()
    assert login(client, "escola-a", world_a.teacher.email, PASSWORD).status_code == 401


def test_deactivation_kills_existing_sessions(world_a: SchoolWorld) -> None:
    teacher_api = ApiClient(world_a.teacher)
    assert teacher_api.get("auth/me").status_code == 200
    admin_api = ApiClient(world_a.admin)
    assert admin_api.post(f"users/{world_a.teacher.id}/deactivate").status_code == 200
    assert teacher_api.get("auth/me").status_code == 401


def test_absolute_session_lifetime(world_a: SchoolWorld, settings: object) -> None:
    api = ApiClient(world_a.student)
    session = api.client.session
    session["ipa_auth_at"] = time.time() - 9 * 3600
    session.save()
    assert api.get("auth/me").status_code == 401


def test_session_bound_to_other_school_is_rejected(
    world_a: SchoolWorld, world_b: SchoolWorld
) -> None:
    api = ApiClient(world_a.admin)
    session = api.client.session
    session["ipa_school_id"] = str(world_b.school.id)  # tampered school binding
    session.save()
    assert api.get("auth/me").status_code == 401


def test_invitation_activation_flow(world_a: SchoolWorld, commits) -> None:  # type: ignore[no-untyped-def]
    admin = ApiClient(world_a.admin)
    with commits():
        response = admin.post(
            "users",
            {
                "email": "nou.alumne@escola-a.test",
                "full_name": "Nou Alumne",
                "role_ids": [str(world_a.roles["STUDENT"].id)],
                "group_id": str(world_a.group.id),
            },
        )
    assert response.status_code == 201, response.content
    assert response.json()["status"] == "INVITED"
    assert len(mail.outbox) == 1
    body = mail.outbox[0].body
    match = re.search(r"/escola-a/activate#token=([A-Za-z0-9_-]+)", body)
    assert match, "activation link must carry the token in the URL fragment"
    token = match.group(1)

    client = Client()
    check = client.post(
        "/api/v1/auth/activation/check",
        data={"school": "escola-a", "token": token},
        content_type="application/json",
    )
    assert check.json() == {"valid": True, "full_name": "Nou Alumne"}
    weak = client.post(
        "/api/v1/auth/activation",
        data={"school": "escola-a", "token": token, "new_password": "12345678"},
        content_type="application/json",
    )
    assert weak.status_code == 422
    codes = {p["code"] for p in weak.json()["error"]["params"]["problems"]}
    assert "password_too_short" in codes or "password_entirely_numeric" in codes
    assert "12345678" not in weak.content.decode()

    ok = client.post(
        "/api/v1/auth/activation",
        data={"school": "escola-a", "token": token, "new_password": PASSWORD},
        content_type="application/json",
    )
    assert ok.status_code == 200
    reuse = client.post(
        "/api/v1/auth/activation",
        data={"school": "escola-a", "token": token, "new_password": PASSWORD},
        content_type="application/json",
    )
    assert reuse.status_code == 422
    assert login(client, "escola-a", "nou.alumne@escola-a.test", PASSWORD).status_code == 200


def test_activation_token_is_school_bound(  # type: ignore[no-untyped-def]
    world_a: SchoolWorld, world_b: SchoolWorld, commits
) -> None:
    with commits():
        ApiClient(world_a.admin).post(
            "users",
            {
                "email": "x@escola-a.test",
                "full_name": "Persona X",
                "role_ids": [str(world_a.roles["TEACHER"].id)],
            },
        )
    token = re.search(r"#token=([A-Za-z0-9_-]+)", mail.outbox[0].body).group(1)  # type: ignore[union-attr]
    response = Client().post(
        "/api/v1/auth/activation/check",
        data={"school": "escola-b", "token": token},
        content_type="application/json",
    )
    assert response.json()["valid"] is False


def test_forgot_password_is_neutral_and_reset_works(world_a: SchoolWorld, commits) -> None:  # type: ignore[no-untyped-def]
    client = Client()
    with commits():
        existing = client.post(
            "/api/v1/auth/password/forgot",
            data={"school": "escola-a", "email": world_a.student.email},
            content_type="application/json",
        )
    missing = client.post(
        "/api/v1/auth/password/forgot",
        data={"school": "escola-a", "email": "ghost@escola-a.test"},
        content_type="application/json",
    )
    assert existing.status_code == missing.status_code == 202
    assert existing.json() == missing.json()
    assert len(mail.outbox) == 1
    token = re.search(
        r"/escola-a/reset-password#token=([A-Za-z0-9_-]+)", mail.outbox[0].body
    ).group(1)  # type: ignore[union-attr]

    other_session = ApiClient(world_a.student)
    assert other_session.get("auth/me").status_code == 200
    new_password = "Another-Strong-Pass-77"
    response = client.post(
        "/api/v1/auth/password/reset",
        data={"school": "escola-a", "token": token, "new_password": new_password},
        content_type="application/json",
    )
    assert response.status_code == 200
    assert other_session.get("auth/me").status_code == 401  # reset signs out everywhere
    assert login(client, "escola-a", world_a.student.email, new_password).status_code == 200
    again = client.post(
        "/api/v1/auth/password/reset",
        data={"school": "escola-a", "token": token, "new_password": PASSWORD},
        content_type="application/json",
    )
    assert again.status_code == 422


def test_expired_reset_token_is_rejected(world_a: SchoolWorld, commits) -> None:  # type: ignore[no-untyped-def]
    with commits():
        Client().post(
            "/api/v1/auth/password/forgot",
            data={"school": "escola-a", "email": world_a.student.email},
            content_type="application/json",
        )
    token = re.search(r"#token=([A-Za-z0-9_-]+)", mail.outbox[0].body).group(1)  # type: ignore[union-attr]
    with owner_mode():
        AccountToken.unscoped.update(expires_at=timezone.now() - timedelta(minutes=1))
    response = Client().post(
        "/api/v1/auth/password/reset",
        data={"school": "escola-a", "token": token, "new_password": "Brand-New-Pass-88"},
        content_type="application/json",
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "token.invalid"


def test_tokens_are_stored_hashed(world_a: SchoolWorld, commits) -> None:  # type: ignore[no-untyped-def]
    with commits():
        Client().post(
            "/api/v1/auth/password/forgot",
            data={"school": "escola-a", "email": world_a.student.email},
            content_type="application/json",
        )
    token = re.search(r"#token=([A-Za-z0-9_-]+)", mail.outbox[0].body).group(1)  # type: ignore[union-attr]
    with owner_mode():
        stored = list(AccountToken.unscoped.values_list("token_hash", flat=True))
    assert token not in stored
    assert all(len(h) == 64 for h in stored)


def test_change_password_keeps_current_session_only(world_a: SchoolWorld) -> None:
    current = ApiClient(world_a.teacher)
    other = ApiClient(world_a.teacher)
    wrong = current.post(
        "auth/password/change", {"current_password": "nope", "new_password": "Totally-New-Pass-5"}
    )
    assert wrong.status_code == 422
    ok = current.post(
        "auth/password/change", {"current_password": PASSWORD, "new_password": "Totally-New-Pass-5"}
    )
    assert ok.status_code == 200
    assert current.get("auth/me").status_code == 200
    assert other.get("auth/me").status_code == 401


def test_admin_can_trigger_reset_email_without_learning_password(  # type: ignore[no-untyped-def]
    world_a: SchoolWorld, commits
) -> None:
    with commits():
        response = ApiClient(world_a.admin).post(f"users/{world_a.teacher.id}/send-password-reset")
    assert response.status_code == 200
    assert "password" not in response.json()
    assert mail.outbox[0].to == [world_a.teacher.email]


def test_logout_invalidates_session(world_a: SchoolWorld) -> None:
    api = ApiClient(world_a.student)
    assert api.post("auth/logout").status_code == 200
    assert api.get("auth/me").status_code == 401
