from __future__ import annotations

import uuid

from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Query, Router, Status

from ipa.assignments import selectors, services
from ipa.assignments.schemas import AssignmentIn, AssignmentOut, NotesIn
from ipa.audit import services as audit
from ipa.core.permissions import Perm
from ipa.core.schemas import ERRORS, Page, PageParams, paginate
from ipa.core.security import Principal, principal, requires

router = Router()

VIEW = (
    Perm.ASSIGNMENTS_VIEW_OWN,
    Perm.ASSIGNMENTS_VIEW_TAUGHT,
    Perm.ASSIGNMENTS_VIEW_GROUP,
    Perm.ASSIGNMENTS_VIEW_ALL,
)


def _detail(caller: Principal, assignment_id: uuid.UUID) -> dict[str, object]:
    assignment = get_object_or_404(
        selectors.with_details(selectors.scoped(caller, "assignments.view")), pk=assignment_id
    )
    return selectors.assignment_payload(assignment, include_notes=selectors.can_see_notes(caller))


@router.get("", response={200: Page[AssignmentOut], **ERRORS})
@requires(*VIEW)
def list_assignments(
    request: HttpRequest,
    page: Query[PageParams],
    student_id: uuid.UUID | None = None,
    status: str | None = None,
    activity_id: uuid.UUID | None = None,
    group_id: uuid.UUID | None = None,
    academic_year_id: uuid.UUID | None = None,
    term_id: uuid.UUID | None = None,
    search: str | None = None,
) -> dict[str, object]:
    caller = principal(request)
    qs = selectors.filter_assignments(
        selectors.scoped(caller, "assignments.view"),
        student_id=student_id,
        statuses=[s for s in (status or "").split(",") if s],
        activity_id=activity_id,
        group_id=group_id,
        academic_year_id=academic_year_id,
        term_id=term_id,
        search=search,
    )
    result = paginate(selectors.with_details(qs).order_by("-assigned_at", "id"), page)
    notes = selectors.can_see_notes(caller)
    result["items"] = [
        selectors.assignment_payload(a, include_notes=notes)
        for a in result["items"]  # type: ignore[attr-defined]
    ]
    if student_id and student_id != caller.user_id:
        audit.record(
            "student.history_viewed", request=request, target_type="user", target_id=student_id
        )
    return result


@router.get("/{uuid:assignment_id}", response={200: AssignmentOut, **ERRORS})
@requires(*VIEW)
def get_assignment(request: HttpRequest, assignment_id: uuid.UUID) -> dict[str, object]:
    return _detail(principal(request), assignment_id)


@router.post("", response={201: AssignmentOut, **ERRORS})
@requires(Perm.ASSIGNMENTS_CREATE_TAUGHT, Perm.ASSIGNMENTS_CREATE_ALL)
def create_assignment(request: HttpRequest, payload: AssignmentIn) -> Status:
    caller = principal(request)
    assignment = services.create_assignment(caller, **payload.dict())
    return Status(201, _detail(caller, assignment.id))


@router.patch("/{uuid:assignment_id}/notes", response={200: AssignmentOut, **ERRORS})
@requires(
    Perm.ASSIGNMENTS_CREATE_TAUGHT,
    Perm.ASSIGNMENTS_CREATE_ALL,
    Perm.ASSIGNMENTS_CLOSE_TAUGHT,
    Perm.ASSIGNMENTS_CLOSE_ALL,
)
def update_notes(request: HttpRequest, assignment_id: uuid.UUID, payload: NotesIn) -> dict:
    caller = principal(request)
    services.update_notes(caller, assignment_id, payload.notes)
    return _detail(caller, assignment_id)


@router.post("/{uuid:assignment_id}/complete", response={200: AssignmentOut, **ERRORS})
@requires(Perm.ASSIGNMENTS_CLOSE_TAUGHT, Perm.ASSIGNMENTS_CLOSE_ALL)
def complete_assignment(request: HttpRequest, assignment_id: uuid.UUID) -> dict[str, object]:
    caller = principal(request)
    services.close_assignment(caller, assignment_id, completed=True)
    return _detail(caller, assignment_id)


@router.post("/{uuid:assignment_id}/incomplete", response={200: AssignmentOut, **ERRORS})
@requires(Perm.ASSIGNMENTS_CLOSE_TAUGHT, Perm.ASSIGNMENTS_CLOSE_ALL)
def incomplete_assignment(request: HttpRequest, assignment_id: uuid.UUID) -> dict[str, object]:
    caller = principal(request)
    services.close_assignment(caller, assignment_id, completed=False)
    return _detail(caller, assignment_id)
