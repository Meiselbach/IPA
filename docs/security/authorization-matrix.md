# Authorization matrix

Source of truth: `backend/ipa/core/permissions.py` (permission codes and system role
templates). Enforcement: `@requires(...)` on every API operation plus scoped selectors and
object checks (ADR 0004). Tests: `backend/tests/test_authorization.py`,
`test_workflows.py`, `test_route_coverage.py`, `test_isolation_api.py`,
`test_isolation_rls.py`, `test_demo_journeys.py`.

**Every row applies inside the user's own school only.** Row-Level Security and
school-scoped queries make other schools' data invisible to every role, including
administrators (404 for any foreign id).

Scopes: **own** = the user's own records · **taught** = the teacher's room slots (as
teacher or as the date's substitute), rooms assigned to them, or proposals they created ·
**group** = students of groups the user tutors in the current academic year · **all** = the
whole (own) school.

Workflows follow the reference branch `codex/upload-clean`
(docs/migration/upload-clean-delta.md).

| Capability | Student | Teacher | Tutor | School admin |
|---|---|---|---|---|
| See proposals (not drafts) | ✓ | ✓ (+ own drafts) | ✓ | ✓ (all states) |
| Create / edit own proposals, present them | — | own | — | all |
| Move a proposal to "En curs" | — | own (**teachers only**) | — | — (needs a teacher role) |
| Finish a proposal | — | own | — | all |
| "A la carta" proposals (one per àmbit and year) | see | use in rooms of the àmbit | see | edit description |
| See students and their proposals | own | taught | **all (school)** | all |
| Teacher/tutor notes on proposals | never | ✓ | ✓ | ✓ |
| See groups and members | — | — | **all (school)** | all |
| Edit academic data (name, IDALU, active/withdrawn), move between groups | — | — | **all (school)** | all |
| Assign rooms a student may book ("Assignar aula") | — | — | **own group** | all |
| Book a room slot for a date / cancel before the date | own | — | **own group** | all |
| Choose the proposal of a pending booking | own | at attendance | own group | all |
| Assign a proposal to a student | — | taught (students in their slots) | — | all |
| Take attendance (hours count only after it) | — | own slots / substitutions | — | all |
| Close a proposal (Finalitzada / Tancada) | — | taught | — | all |
| Weekly calendar | bookable rooms | own slots | **all (school)** | all |
| Rosters of a date | — | own slots | **all (school)**, read-only | all |
| Weekly timetable, room closures, substitutions | — | — | — | ✓ |
| Student record (hours per àmbit) + PDF/XLSX/CSV | own | — | **own group** | all |
| Reports: dashboard, students without proposal | — | — | **all (school)** | all |
| Bulk CSV exports, XLSX import, promotion | — | — | — | ✓ (audited) |
| Users, roles, groups, years/terms, rooms, àmbits, school settings | — | — | — | ✓ |
| Audit log | — | — | — | ✓ |
| Notifications | own | own | own | own |

A caller who can *see* an object but may not act on it gets **403** with a specific code
(`student.out_of_scope`, `assignment.out_of_scope`, `attendance.not_your_slot`); objects the
caller cannot see, and every other school's object, answer **404**.

## Change log

- **2026-09-29 — realignment with `codex/upload-clean`.** Rooms have a weekly timetable and
  students book dated slots; teachers choose the proposal while taking attendance (creating
  the assignment); tutors no longer create or start proposals — they assign rooms, book for
  their own group, edit academic data and read their group's records. Only teachers start
  proposals. New codes: `activities.start`, `assignments.create.taught`, `bookings.manage.*`,
  `records.*`, `space_access.manage.*`, `students.edit.all`, `timetable.manage.all`.
  Removed: `assignments.create.group`, `assignments.start.*`, `enrollments.manage.*`,
  `presence.check.*`, `schedule.view.group`, `reports.view.group`. Existing schools are
  updated by migration `accounts.0005_upload_clean_roles` (custom roles keep equivalent
  codes where they exist).
- **2026-09-29 — tutors see the whole school.** At the school's explicit request, the TUTOR
  system role has school-wide *visibility* (`groups.view.all`, `assignments.view.all`,
  `schedule.view.all`, `reports.view.all`). Actions stay limited to the tutor's own group.
  Migration `accounts.0003_tutor_school_wide_visibility`.

## Custom roles

Schools can combine any permission codes into custom roles (Settings → Roles). System
roles (STUDENT, TEACHER, TUTOR, SCHOOL_ADMIN) cannot be edited or deleted by schools; they
are updated only through code (`manage.py sync_system_roles` or a data migration).
Permission changes take effect on the user's next request (no re-login needed).
