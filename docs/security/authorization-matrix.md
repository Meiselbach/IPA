# Authorization matrix

Source of truth: `backend/ipa/core/permissions.py` (permission codes and system role
templates). Enforcement: `@requires(...)` on every API operation plus scoped selectors and
object checks (ADR 0004). Tests: `backend/tests/test_authorization.py`,
`test_route_coverage.py`, `test_isolation_api.py`, `test_isolation_rls.py`.

**Every row applies inside the user's own school only.** Row-Level Security and
school-scoped queries make other schools' data invisible to every role, including
administrators (404 for any foreign id).

Scopes: **own** = the user's own records · **taught** = activities the teacher created, in
spaces assigned to them, or sessions they instruct · **group** = students of groups the user
tutors in the current academic year · **all** = the whole (own) school.

| Capability | Student | Teacher | Tutor | School admin |
|---|---|---|---|---|
| See published activities | ✓ | ✓ | ✓ | ✓ (all states) |
| Create/edit/publish/archive activities | — | own | — | all |
| Manage sessions of an activity | — | own activities | — | all |
| See students and their IPA histories | own history | taught | **all (school)** | all |
| Teacher/tutor notes on assignments | never | ✓ | ✓ | ✓ |
| See groups and members | — | — | **all (school)** | all |
| Assign an activity to a student | — | — | **own group** | all |
| Start an assignment (assigned → in progress) | — | via attendance | **own group** | all |
| Close assignment (completed / incomplete) | — | taught | — | all |
| Place / remove own timetable placements | ✓ | — | — | any student |
| Timetable board and rosters | own timetable | taught sessions | **all (school)** | all |
| Mark class attendance | — | taught sessions | — | all |
| Presence check | — | — | **own group** | all |
| Reports: dashboard, students without active IPA | — | — | **all (school)** | all |
| CSV export | — | — | — | ✓ (audited) |
| Users, roles, groups, years/terms, spaces, school settings | — | — | — | ✓ |
| Audit log | — | — | — | ✓ |
| Notifications | own | own | own | own |

## Change log

- **2026-09-29 — tutors see the whole school.** At the school's explicit request, the TUTOR
  system role was changed from group-scoped to school-wide *visibility*
  (`groups.view.all`, `assignments.view.all`, `schedule.view.all`, `reports.view.all`).
  Actions stay group-scoped (`assignments.create.group`, `assignments.start.group`,
  `presence.check.group`) on least-privilege grounds; a school that wants tutors to act on
  every student can create a custom role combining the `.all` permissions.
  Applied to existing schools by migration `accounts.0003_tutor_school_wide_visibility`.
  The UI marks each student with `is_tutee` so action buttons appear only where allowed.
  Acting on a visible student outside the tutor's group returns 403 `*.out_of_scope`
  (not 404, since the student is visible); foreign-school ids stay 404.
  End-to-end coverage on both demo schools: `backend/tests/test_demo_journeys.py`.

## Custom roles

Schools can combine any permission codes into custom roles (Settings → Roles). System
roles (STUDENT, TEACHER, TUTOR, SCHOOL_ADMIN) cannot be edited or deleted by schools; they
are updated only through code (`manage.py sync_system_roles` or a data migration).
Permission changes take effect on the user's next request (no re-login needed).
