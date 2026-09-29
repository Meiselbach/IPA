from __future__ import annotations

import uuid

from django.db.models import Prefetch, Q, QuerySet

from ipa.academics.models import GroupMembership
from ipa.accounts.models import User, UserRole
from ipa.core.ordering import by_text
from ipa.core.permissions import RoleTemplate


def users_with_details() -> QuerySet[User]:
    return User.objects.prefetch_related(
        Prefetch("user_roles", queryset=UserRole.objects.select_related("role")),
        Prefetch(
            "group_memberships",
            queryset=GroupMembership.objects.select_related("group__academic_year").order_by(
                "-group__academic_year__start_date"
            ),
        ),
    )


def search_users(
    *,
    search: str | None = None,
    role: str | None = None,
    status: str | None = None,
    group_id: uuid.UUID | None = None,
) -> QuerySet[User]:
    qs = users_with_details()
    if search:
        qs = qs.filter(Q(full_name__icontains=search) | Q(email__icontains=search))
    if role:
        qs = qs.filter(user_roles__role__code=role)
    if status:
        qs = qs.filter(status=status)
    if group_id:
        qs = qs.filter(group_memberships__group_id=group_id)
    return qs.distinct().order_by(by_text("full_name"), "id")


def students() -> QuerySet[User]:
    """Users holding the system STUDENT role (the reference required role ALUMNO)."""
    return User.objects.filter(user_roles__role__code=RoleTemplate.STUDENT.value).distinct()


def is_student(user: User) -> bool:
    return user.user_roles.filter(role__code=RoleTemplate.STUDENT.value).exists()


def user_payload(user: User, *, detail: bool = False) -> dict[str, object]:
    data: dict[str, object] = {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "idalu": user.idalu,
        "status": user.status,
        "roles": [{"id": ur.role.id, "name": ur.role.code} for ur in user.user_roles.all()],
        "groups": [
            {
                "id": m.group.id,
                "name": m.group.name,
                "academic_year": {
                    "id": m.group.academic_year.id,
                    "name": m.group.academic_year.name,
                },
            }
            for m in user.group_memberships.all()
        ],
        "last_login": user.last_login,
        "created_at": user.created_at,
    }
    if detail:
        from ipa.spaces.models import SpaceTeacher

        data["activated_at"] = user.activated_at
        data["deactivated_at"] = user.deactivated_at
        data["spaces"] = [
            {"id": st.space.id, "name": st.space.name}
            for st in SpaceTeacher.objects.filter(teacher=user).select_related("space")
        ]
    return data
