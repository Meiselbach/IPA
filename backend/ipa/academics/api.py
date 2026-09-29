from __future__ import annotations

import uuid

from django.db.models import Prefetch
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Query, Router, Status

from ipa.academics import selectors, services
from ipa.academics.models import AcademicYear, Group, GroupMembership, Term
from ipa.academics.schemas import (
    AcademicYearIn,
    AcademicYearOut,
    AcademicYearPatch,
    GroupDetailOut,
    GroupIn,
    GroupOut,
    GroupPatch,
    StudentIdsIn,
    StudentOut,
    TermIn,
    TermOut,
    TermPatch,
)
from ipa.audit import services as audit
from ipa.core.ordering import by_text
from ipa.core.permissions import Perm
from ipa.core.schemas import ERRORS, OkOut, Page, PageParams, paginate
from ipa.core.security import principal, requires

router = Router()

STAFF_STUDENT_VIEW = (
    Perm.ASSIGNMENTS_VIEW_TAUGHT,
    Perm.ASSIGNMENTS_VIEW_GROUP,
    Perm.ASSIGNMENTS_VIEW_ALL,
)

# ------------------------------------------------------------------ academic years


@router.get("/academic-years", response={200: list[AcademicYearOut], **ERRORS})
@requires()
def list_academic_years(request: HttpRequest) -> list[AcademicYear]:
    return list(AcademicYear.objects.all())


@router.post("/academic-years", response={201: AcademicYearOut, **ERRORS})
@requires(Perm.ACADEMICS_MANAGE)
def create_academic_year(request: HttpRequest, payload: AcademicYearIn) -> Status:
    year = AcademicYear(**payload.dict())
    return Status(201, services.save_academic_year(year, actor=principal(request).user))


@router.patch("/academic-years/{uuid:year_id}", response={200: AcademicYearOut, **ERRORS})
@requires(Perm.ACADEMICS_MANAGE)
def update_academic_year(
    request: HttpRequest, year_id: uuid.UUID, payload: AcademicYearPatch
) -> AcademicYear:
    year = get_object_or_404(AcademicYear.objects, pk=year_id)
    for key, value in payload.dict(exclude_unset=True).items():
        if value is not None:
            setattr(year, key, value)
    return services.save_academic_year(year, actor=principal(request).user)


@router.post(
    "/academic-years/{uuid:year_id}/make-current", response={200: AcademicYearOut, **ERRORS}
)
@requires(Perm.ACADEMICS_MANAGE)
def make_current(request: HttpRequest, year_id: uuid.UUID) -> AcademicYear:
    year = get_object_or_404(AcademicYear.objects, pk=year_id)
    return services.make_current(year, actor=principal(request).user)


@router.delete("/academic-years/{uuid:year_id}", response={200: OkOut, **ERRORS})
@requires(Perm.ACADEMICS_MANAGE)
def delete_academic_year(request: HttpRequest, year_id: uuid.UUID) -> OkOut:
    year = get_object_or_404(AcademicYear.objects, pk=year_id)
    services.delete_protected(
        year, "academic_year.in_use", actor=principal(request).user, target_type="academic_year"
    )
    return OkOut()


# ------------------------------------------------------------------ terms


@router.get("/academic-years/{uuid:year_id}/terms", response={200: list[TermOut], **ERRORS})
@requires()
def list_terms(request: HttpRequest, year_id: uuid.UUID) -> list[Term]:
    year = get_object_or_404(AcademicYear.objects, pk=year_id)
    return list(Term.objects.filter(academic_year=year))


@router.post("/academic-years/{uuid:year_id}/terms", response={201: TermOut, **ERRORS})
@requires(Perm.ACADEMICS_MANAGE)
def create_term(request: HttpRequest, year_id: uuid.UUID, payload: TermIn) -> Status:
    year = get_object_or_404(AcademicYear.objects, pk=year_id)
    term = Term(academic_year=year, **payload.dict())
    return Status(201, services.save_term(term, actor=principal(request).user))


@router.patch("/terms/{uuid:term_id}", response={200: TermOut, **ERRORS})
@requires(Perm.ACADEMICS_MANAGE)
def update_term(request: HttpRequest, term_id: uuid.UUID, payload: TermPatch) -> Term:
    term = get_object_or_404(Term.objects.select_related("academic_year"), pk=term_id)
    for key, value in payload.dict(exclude_unset=True).items():
        if value is not None:
            setattr(term, key, value)
    return services.save_term(term, actor=principal(request).user)


@router.delete("/terms/{uuid:term_id}", response={200: OkOut, **ERRORS})
@requires(Perm.ACADEMICS_MANAGE)
def delete_term(request: HttpRequest, term_id: uuid.UUID) -> OkOut:
    term = get_object_or_404(Term.objects, pk=term_id)
    services.delete_protected(
        term, "term.in_use", actor=principal(request).user, target_type="term"
    )
    return OkOut()


# ------------------------------------------------------------------ groups


def _group_out(group: Group) -> dict[str, object]:
    return {
        "id": group.id,
        "name": group.name,
        "academic_year": {"id": group.academic_year.id, "name": group.academic_year.name},
        "tutor": (
            {"id": group.tutor.id, "full_name": group.tutor.full_name} if group.tutor else None
        ),
        "student_count": getattr(group, "student_count", group.memberships.count()),
    }


@router.get("/groups", response={200: list[GroupOut], **ERRORS})
@requires(Perm.GROUPS_VIEW_GROUP, Perm.GROUPS_VIEW_ALL)
def list_groups(request: HttpRequest, academic_year_id: uuid.UUID | None = None) -> list[dict]:
    qs = selectors.visible_groups(principal(request))
    if academic_year_id:
        qs = qs.filter(academic_year_id=academic_year_id)
    return [_group_out(g) for g in qs.order_by("academic_year__start_date", by_text("name"))]


@router.get("/groups/{uuid:group_id}", response={200: GroupDetailOut, **ERRORS})
@requires(Perm.GROUPS_VIEW_GROUP, Perm.GROUPS_VIEW_ALL)
def get_group(request: HttpRequest, group_id: uuid.UUID) -> dict[str, object]:
    group = get_object_or_404(
        selectors.visible_groups(principal(request)).prefetch_related(
            Prefetch(
                "memberships",
                queryset=GroupMembership.objects.select_related("student").order_by(
                    by_text("student__full_name")
                ),
            )
        ),
        pk=group_id,
    )
    audit.record("group.viewed", request=request, target_type="group", target_id=group.id)
    return {
        **_group_out(group),
        "students": [
            {"id": m.student.id, "full_name": m.student.full_name, "email": m.student.email}
            for m in group.memberships.all()
        ],
    }


@router.post("/groups", response={201: GroupOut, **ERRORS})
@requires(Perm.ACADEMICS_MANAGE)
def create_group(request: HttpRequest, payload: GroupIn) -> Status:
    year = get_object_or_404(AcademicYear.objects, pk=payload.academic_year_id)
    group = Group(name=payload.name, academic_year=year, tutor_id=payload.tutor_id)
    services.save_group(group, actor=principal(request).user)
    return Status(
        201, _group_out(Group.objects.select_related("academic_year", "tutor").get(pk=group.id))
    )


@router.patch("/groups/{uuid:group_id}", response={200: GroupOut, **ERRORS})
@requires(Perm.ACADEMICS_MANAGE)
def update_group(request: HttpRequest, group_id: uuid.UUID, payload: GroupPatch) -> dict:
    group = get_object_or_404(Group.objects, pk=group_id)
    if payload.name is not None:
        group.name = payload.name
    if payload.clear_tutor:
        group.tutor_id = None
    elif payload.tutor_id is not None:
        group.tutor_id = payload.tutor_id
    services.save_group(group, actor=principal(request).user)
    return _group_out(Group.objects.select_related("academic_year", "tutor").get(pk=group.id))


@router.delete("/groups/{uuid:group_id}", response={200: OkOut, **ERRORS})
@requires(Perm.ACADEMICS_MANAGE)
def delete_group(request: HttpRequest, group_id: uuid.UUID) -> OkOut:
    group = get_object_or_404(Group.objects, pk=group_id)
    GroupMembership.objects.filter(group=group).delete()
    services.delete_protected(
        group, "group.in_use", actor=principal(request).user, target_type="group"
    )
    return OkOut()


@router.post("/groups/{uuid:group_id}/students", response={200: OkOut, **ERRORS})
@requires(Perm.ACADEMICS_MANAGE)
def add_students(request: HttpRequest, group_id: uuid.UUID, payload: StudentIdsIn) -> OkOut:
    services.add_students_to_group(group_id, payload.student_ids, actor=principal(request).user)
    return OkOut()


@router.delete(
    "/groups/{uuid:group_id}/students/{uuid:student_id}", response={200: OkOut, **ERRORS}
)
@requires(Perm.ACADEMICS_MANAGE)
def remove_student(request: HttpRequest, group_id: uuid.UUID, student_id: uuid.UUID) -> OkOut:
    group = get_object_or_404(Group.objects, pk=group_id)
    services.remove_student_from_group(group, student_id, actor=principal(request).user)
    return OkOut()


# ------------------------------------------------------------------ student directory


@router.get("/students", response={200: Page[StudentOut], **ERRORS})
@requires(*STAFF_STUDENT_VIEW)
def list_students(
    request: HttpRequest,
    page: Query[PageParams],
    search: str | None = None,
    group_id: uuid.UUID | None = None,
    academic_year_id: uuid.UUID | None = None,
    tutees_only: bool = False,
) -> dict[str, object]:
    caller = principal(request)
    tutees = set(selectors.tutored_student_ids(caller.user_id).values_list("student_id", flat=True))
    qs = selectors.visible_students(caller).prefetch_related(
        Prefetch("group_memberships", queryset=GroupMembership.objects.select_related("group"))
    )
    if search:
        from django.db.models import Q

        qs = qs.filter(Q(full_name__icontains=search) | Q(email__icontains=search))
    if group_id:
        qs = qs.filter(group_memberships__group_id=group_id)
    if academic_year_id:
        qs = qs.filter(group_memberships__group__academic_year_id=academic_year_id)
    if tutees_only:
        qs = qs.filter(pk__in=tutees)
    result = paginate(qs.distinct().order_by(by_text("full_name"), "id"), page)
    result["items"] = [
        {
            "id": s.id,
            "full_name": s.full_name,
            "email": s.email,
            "status": s.status,
            "groups": [
                {
                    "id": m.group.id,
                    "name": m.group.name,
                    "academic_year_id": m.group.academic_year_id,
                }
                for m in s.group_memberships.all()
            ],
            "is_tutee": s.id in tutees,
        }
        for s in result["items"]  # type: ignore[attr-defined]
    ]
    return result
