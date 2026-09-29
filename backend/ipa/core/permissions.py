"""Permission catalogue and role templates (ADR 0004).

Permission codes are defined in code because each one is enforced by code. Roles are school
data (``accounts.Role``) holding lists of these codes; the templates below seed every new
school and can be extended per school without code changes.

Scoped permissions end with one of the scopes below and are interpreted by selectors:

* ``own``    – the caller's own records (students)
* ``taught`` – records linked to the caller's room slots (as teacher or substitute), rooms
  assigned to them, or activities they created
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
    # Academic data of students (name, IDALU, active/withdrawn) and moves between groups
    STUDENTS_EDIT_ALL = "students.edit.all"
    SPACES_MANAGE = "spaces.manage.all"
    # Rooms a student may book ("Assignar aula")
    SPACE_ACCESS_GROUP = "space_access.manage.group"
    SPACE_ACCESS_ALL = "space_access.manage.all"
    # Activities (IPA proposals)
    ACTIVITIES_VIEW = "activities.view"
    ACTIVITIES_MANAGE_OWN = "activities.manage.own"
    ACTIVITIES_MANAGE_ALL = "activities.manage.all"
    # Only teachers move a proposal to "En curs" (school requirement, 2026-09-03)
    ACTIVITIES_START = "activities.start"
    # Assignments of activities to students
    ASSIGNMENTS_VIEW_OWN = "assignments.view.own"
    ASSIGNMENTS_VIEW_TAUGHT = "assignments.view.taught"
    ASSIGNMENTS_VIEW_GROUP = "assignments.view.group"
    ASSIGNMENTS_VIEW_ALL = "assignments.view.all"
    ASSIGNMENTS_CREATE_TAUGHT = "assignments.create.taught"
    ASSIGNMENTS_CREATE_ALL = "assignments.create.all"
    ASSIGNMENTS_CLOSE_TAUGHT = "assignments.close.taught"
    ASSIGNMENTS_CLOSE_ALL = "assignments.close.all"
    # Room bookings (a student's reservation of a slot on a date)
    BOOKINGS_OWN = "bookings.manage.own"
    BOOKINGS_GROUP = "bookings.manage.group"
    BOOKINGS_ALL = "bookings.manage.all"
    # Attendance on bookings (the slot's teacher or substitute)
    ATTENDANCE_MARK_TAUGHT = "attendance.mark.taught"
    ATTENDANCE_MARK_ALL = "attendance.mark.all"
    # Room timetable: rosters, weekly slots, closures and substitutions
    SCHEDULE_VIEW_TAUGHT = "schedule.view.taught"
    SCHEDULE_VIEW_ALL = "schedule.view.all"
    TIMETABLE_MANAGE = "timetable.manage.all"
    # Student records (hours per àmbit) and their PDF/XLSX/CSV exports
    RECORDS_VIEW_OWN = "records.view.own"
    RECORDS_VIEW_GROUP = "records.view.group"
    RECORDS_VIEW_ALL = "records.view.all"
    # Reports, bulk exports and imports
    REPORTS_VIEW_ALL = "reports.view.all"
    REPORTS_EXPORT_ALL = "reports.export.all"
    RECORDS_IMPORT_ALL = "records.import.all"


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
            Perm.BOOKINGS_OWN,
            Perm.RECORDS_VIEW_OWN,
        ],
    },
    # Teachers work on their own room slots: attendance, choosing the proposal (which creates
    # the assignment), closing it, and their own proposals.
    RoleTemplate.TEACHER: {
        "name": "Docent",
        "permissions": [
            Perm.ACTIVITIES_VIEW,
            Perm.ACTIVITIES_MANAGE_OWN,
            Perm.ACTIVITIES_START,
            Perm.ASSIGNMENTS_VIEW_TAUGHT,
            Perm.ASSIGNMENTS_CREATE_TAUGHT,
            Perm.ASSIGNMENTS_CLOSE_TAUGHT,
            Perm.ATTENDANCE_MARK_TAUGHT,
            Perm.SCHEDULE_VIEW_TAUGHT,
        ],
    },
    # Tutors SEE every student of their own school (explicit school request, 2026-09-29) and
    # edit academic data; for their OWN group they open records, assign rooms and book slots.
    # They do not create or start assignments (reference `codex/upload-clean`).
    # Row-Level Security keeps other schools invisible in every case.
    RoleTemplate.TUTOR: {
        "name": "Tutor/a",
        "permissions": [
            Perm.ACTIVITIES_VIEW,
            Perm.GROUPS_VIEW_ALL,
            Perm.STUDENTS_EDIT_ALL,
            Perm.ASSIGNMENTS_VIEW_ALL,
            Perm.SPACE_ACCESS_GROUP,
            Perm.BOOKINGS_GROUP,
            Perm.SCHEDULE_VIEW_ALL,
            Perm.RECORDS_VIEW_GROUP,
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
