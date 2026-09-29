"""Permission catalogue and role templates (ADR 0004).

Permission codes are defined in code because each one is enforced by code. Roles are school
data (``accounts.Role``) holding lists of these codes; the templates below seed every new
school and can be extended per school without code changes.

Scoped permissions end with one of the scopes below and are interpreted by selectors:

* ``own``    – the caller's own records (students)
* ``taught`` – records linked to activities the caller created or to spaces assigned to them
* ``group``  – students in groups the caller tutors (current academic year)
* ``all``    – the whole school
"""

from __future__ import annotations

from enum import StrEnum


class Scope(StrEnum):
    OWN = "own"
    TAUGHT = "taught"
    GROUP = "group"
    ALL = "all"


class Perm(StrEnum):
    # School configuration
    SCHOOL_MANAGE = "school.manage"
    ROLES_MANAGE = "roles.manage"
    AUDIT_VIEW = "audit.view.all"
    # People and structure
    USERS_VIEW = "users.view.all"
    USERS_MANAGE = "users.manage.all"
    ACADEMICS_MANAGE = "academics.manage.all"
    GROUPS_VIEW_GROUP = "groups.view.group"
    GROUPS_VIEW_ALL = "groups.view.all"
    SPACES_MANAGE = "spaces.manage.all"
    # Activities (IPA proposals)
    ACTIVITIES_VIEW = "activities.view"
    ACTIVITIES_MANAGE_OWN = "activities.manage.own"
    ACTIVITIES_MANAGE_ALL = "activities.manage.all"
    # Assignments of activities to students
    ASSIGNMENTS_VIEW_OWN = "assignments.view.own"
    ASSIGNMENTS_VIEW_TAUGHT = "assignments.view.taught"
    ASSIGNMENTS_VIEW_GROUP = "assignments.view.group"
    ASSIGNMENTS_VIEW_ALL = "assignments.view.all"
    ASSIGNMENTS_CREATE_GROUP = "assignments.create.group"
    ASSIGNMENTS_CREATE_ALL = "assignments.create.all"
    ASSIGNMENTS_START_GROUP = "assignments.start.group"
    ASSIGNMENTS_START_ALL = "assignments.start.all"
    ASSIGNMENTS_CLOSE_TAUGHT = "assignments.close.taught"
    ASSIGNMENTS_CLOSE_ALL = "assignments.close.all"
    # Timetable placements
    ENROLLMENTS_SELF = "enrollments.manage.own"
    ENROLLMENTS_MANAGE_ALL = "enrollments.manage.all"
    # Attendance (teacher class attendance) and presence checks (tutors)
    ATTENDANCE_MARK_TAUGHT = "attendance.mark.taught"
    ATTENDANCE_MARK_ALL = "attendance.mark.all"
    PRESENCE_CHECK_GROUP = "presence.check.group"
    PRESENCE_CHECK_ALL = "presence.check.all"
    # Rosters on the timetable
    SCHEDULE_VIEW_TAUGHT = "schedule.view.taught"
    SCHEDULE_VIEW_GROUP = "schedule.view.group"
    SCHEDULE_VIEW_ALL = "schedule.view.all"
    # Reports
    REPORTS_VIEW_GROUP = "reports.view.group"
    REPORTS_VIEW_ALL = "reports.view.all"
    REPORTS_EXPORT_ALL = "reports.export.all"


ALL_PERMISSIONS: frozenset[str] = frozenset(p.value for p in Perm)


def split(code: str) -> tuple[str, Scope | None]:
    """``"assignments.view.group"`` → ``("assignments.view", Scope.GROUP)``."""
    base, _, last = code.rpartition(".")
    if last in Scope.__members__.values():
        return base, Scope(last)
    return code, None


class RoleTemplate(StrEnum):
    STUDENT = "STUDENT"
    TEACHER = "TEACHER"
    TUTOR = "TUTOR"
    SCHOOL_ADMIN = "SCHOOL_ADMIN"


ROLE_TEMPLATES: dict[RoleTemplate, dict[str, object]] = {
    RoleTemplate.STUDENT: {
        "name": "Alumne",
        "permissions": [
            Perm.ACTIVITIES_VIEW,
            Perm.ASSIGNMENTS_VIEW_OWN,
            Perm.ENROLLMENTS_SELF,
        ],
    },
    RoleTemplate.TEACHER: {
        "name": "Docent",
        "permissions": [
            Perm.ACTIVITIES_VIEW,
            Perm.ACTIVITIES_MANAGE_OWN,
            Perm.ASSIGNMENTS_VIEW_TAUGHT,
            Perm.ASSIGNMENTS_CLOSE_TAUGHT,
            Perm.ATTENDANCE_MARK_TAUGHT,
            Perm.SCHEDULE_VIEW_TAUGHT,
        ],
    },
    # Tutors SEE every student of their own school (explicit school request, 2026-09-29);
    # they still ACT (assign, start, presence checks) only on students of their own groups.
    # Row-Level Security keeps other schools invisible in every case.
    RoleTemplate.TUTOR: {
        "name": "Tutor/a",
        "permissions": [
            Perm.ACTIVITIES_VIEW,
            Perm.GROUPS_VIEW_ALL,
            Perm.ASSIGNMENTS_VIEW_ALL,
            Perm.ASSIGNMENTS_CREATE_GROUP,
            Perm.ASSIGNMENTS_START_GROUP,
            Perm.PRESENCE_CHECK_GROUP,
            Perm.SCHEDULE_VIEW_ALL,
            Perm.REPORTS_VIEW_ALL,
        ],
    },
    RoleTemplate.SCHOOL_ADMIN: {
        "name": "Administració",
        "permissions": sorted(
            p
            for p in Perm
            if p.value.endswith(".all")
            or p in {Perm.SCHOOL_MANAGE, Perm.ROLES_MANAGE, Perm.ACTIVITIES_VIEW}
        ),
    },
}
