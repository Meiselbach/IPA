# ADR 0004 — Authorization: deny-by-default permissions with scoped object rules

- Status: accepted
- Date: 2026-09-28

## Context

In the reference application a missing `@Roles` decorator made an endpoint available to every
role, and teacher/tutor scoping existed only as frontend filtering. That exposed every
student's data to every logged-in user.

## Decision

- **Permissions are codes defined in code** (`ipa/core/permissions.py`), e.g.
  `assignments.view.group`. A permission may carry a **scope suffix**: `own`, `taught`,
  `group` or `all`. Scopes are interpreted by selectors (querysets) and object checks:
  - `own` — the student themself
  - `taught` — students/objects connected to activities the teacher created or to spaces
    assigned to the teacher
  - `group` — students in groups the user tutors
  - `all` — the whole school
- **Roles are data**: each school has roles (seeded from templates STUDENT, TEACHER, TUTOR,
  SCHOOL_ADMIN) that hold a list of permission codes. Schools can add custom roles
  (e.g. "Coordinació") by combining existing permissions without code changes. System roles
  cannot be deleted.
- **Deny by default**: every API operation must declare `@requires(...)` or `@public`. A test
  enumerates all routes and fails if one has neither.
- **Object-level checks**: a lookup for an object outside the caller's scope returns **404**
  (not 403), so existence is not revealed. Exception (2026-09-29): when the caller can
  already *see* the object but may not act on it (e.g. a tutor and another group's
  student), the API answers **403** with a specific code (`student.out_of_scope`,
  `assignment.out_of_scope`, `enrollment.out_of_scope`); nothing new is revealed and the
  user gets an accurate message. Other schools' objects are always 404.
- Permission and role changes are audited and apply on the user's next request (permissions
  are loaded per request, so no re-login is needed).

## Consequences

- Adding a role or adjusting what a role can do is a data change.
- Adding a genuinely new capability still requires code (a new permission code and its
  enforcement), which is intended.

## Amendment 2026-09-29

The TUTOR system role now has school-wide *view* scope (groups, students' histories,
timetable, reports) at the school's explicit request; tutor *actions* remain group-scoped.
See docs/security/authorization-matrix.md.
