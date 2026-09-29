# Migration matrix

Legend: **Retain** = same behaviour, new implementation · **Redesign** = same purpose, changed
behaviour/model · **Replace** = different mechanism · **Remove** = not carried over (with reason).

## Platform and security

| Reference item | Decision | New design / reason |
|---|---|---|
| JWT in localStorage, 8 h, roles in token | Replace | Server-side sessions, HttpOnly cookie, CSRF, revocation via security stamp (ADR 0002) |
| Admin chooses user passwords, shared `password123` | Replace | Invitation + single-use activation link; user chooses password; demo accounts only in `local`/`demo` environments with generated identities |
| No password recovery | Replace | Forgot/reset flow with single-use expiring token; neutral responses |
| `@Roles` optional (missing = open to all) | Replace | Deny-by-default `@requires` on every operation; route-coverage test (ADR 0004) |
| Frontend-only scoping for teacher/tutor | Replace | Server-side scoped selectors + object-level checks (404 outside scope) |
| Global users/roles, no tenancy | Redesign | Schools as tenants, `school_id` everywhere, composite FKs, RLS (ADR 0003) |
| Soft-deleted users can log in | Redesign | Explicit status (INVITED/ACTIVE/DEACTIVATED); deactivation revokes sessions |
| `enableCors()` wildcard, public Swagger | Replace | Same-origin, no CORS; OpenAPI docs only outside production (or behind auth) |
| No logging/audit/health | Replace | JSON logs with redaction, request ids, audit table, `/healthz`, `/readyz` |
| `avatarUrl` arbitrary URL | Remove | Privacy by default (no photos of minors; SSRF/tracking risk); initials shown instead |
| Hard-coded 11:45–13:15, Mon–Fri, trimester=1 | Redesign | School settings: teaching weekdays + time slots (data) |
| Trimester computed with Easter rule | Redesign | Terms stored per academic year (dates entered by the school) |
| "Course 1r–4t ESO" parsed from group names | Redesign | History filter by academic year; group per year shown from membership data |
| Fixed àmbit list (5) and space types | Redesign | School-managed àmbits (data); space type is free text with suggestions |
| Status "assigned" inferred from note text | Redesign | Explicit status `ASSIGNED` → `IN_PROGRESS` → `COMPLETED`/`INCOMPLETE` + status history table |
| `attendedAt` once per enrollment | Redesign | Attendance per enrollment **per date** (class attendance by teachers, presence checks by tutors); class count derived |
| CSV export (formula injection, alpha library) | Redesign | Python `csv` writer with formula neutralisation, filters, audit event |
| Notifications stored as Spanish text | Redesign | Type + parameters, translated by the frontend; notification bell added (was never shown) |
| Session `trimester`, `location` free text | Remove / Redesign | Trimester was always 1 (meaningless); location comes from the space |
| Seed with realistic names and shared password | Replace | Synthetic seed (2 schools, generated identities), local/demo only |

## Endpoints and journeys

| Reference | Decision | New endpoint / screen |
|---|---|---|
| POST /auth/login, /logout, GET /auth/me | Retain | `POST /auth/login` (+school), `POST /auth/logout`, `GET /auth/me` (+permissions) |
| — | New | activation, forgot/reset password, change password, sign out other sessions, language preference |
| Users CRUD + roles | Retain/Redesign | `/users` (invite, edit, deactivate/reactivate, resend invitation, send reset link, set roles, teacher spaces), CSV import with preview |
| Courses CRUD | Redesign | `/academic-years` (+ current year) and `/academic-years/{id}/terms` |
| Groups CRUD + members | Retain | `/groups`, `/groups/{id}/students`; **new admin UI** (reference had none) |
| Spaces CRUD | Retain | `/spaces`, `/spaces/{id}/teachers`; teacher emails not exposed to students |
| Activities CRUD/publish/archive/delete | Retain | `/activities`, `/activities/{id}/publish`, `/archive`; teachers manage their own activities |
| Activity sessions list/create/edit/delete | Redesign | Sessions generated from school time slots on publish; `/activities/{id}/sessions` list, `PATCH/DELETE /sessions/{id}` (space, instructor, cancel) |
| GET /sessions (everything) | Redesign | `/sessions` returns counts only; rosters via `/sessions/{id}/roster?date=` with scope checks |
| POST /assignments | Retain | `/assignments` (scope: tutor → own group, admin → all) + notification |
| POST /assignments/assign-to-session | Redesign | `POST /enrollments` with `student_id` for admins (creates the placement; assignment must exist) |
| GET /assignments/teacher-spaces, /student/:id, /:id | Redesign | `GET /assignments?student=&status=&group=&academic_year=&term=` scoped by permission |
| PATCH complete/incomplete/in-progress | Retain | `POST /assignments/{id}/complete`, `/incomplete`, `/start` |
| POST /enrollments, /enrollments/place | Redesign | `POST /enrollments {assignment_id, weekday, time_slot_id}` (finds/creates the session atomically) |
| PUT /enrollments/:id (move) | Remove | Unused by the UI; equivalent to remove + place, which keeps rules in one place |
| DELETE /enrollments/assignment/:id | Remove | Unused by the UI |
| DELETE /enrollments/:id | Retain (bug fixed) | Admin can now delete placements too |
| PATCH /enrollments/:id/attendance | Redesign | `PUT /enrollments/{id}/attendance/{date}` and `PUT /enrollments/{id}/presence/{date}` |
| GET /enrollments/schedule/:studentId | Redesign | `GET /schedule/me` (student) |
| Notifications | Retain | `/notifications`, `/notifications/{id}/read`, `/notifications/read-all` |
| Reports dashboard / without IPA / CSV | Retain | `/reports/dashboard`, `/reports/students-without-active-ipa` (tutor: own groups), `/reports/assignments.csv` |
| — | New | School settings, time slots, àmbits, roles & permissions, audit log viewer, health checks |
| Student timetable + history | Retain | Same interactions, server-side filters, per-date view |
| Teacher board + follow-up | Retain | Same, with per-date attendance |
| Tutor board + students + assign/start | Retain | Tutors see **all students of their own school** (school request 2026-09-29); assign/start/presence only for their own group |
| Admin dashboard, users, activities, spaces, reports | Retain | Same screens, plus groups/academic-year management |

## Deliberate behaviour changes needing product confirmation

1. ~~Tutor timetable limited to own students~~ — reverted on 2026-09-29 at the school's request:
   tutors see every student of their own school (never other schools); actions stay group-scoped.
2. Capacity is shown but not enforced by default (reference behaviour); schools can enable
   enforcement in settings.
3. A teacher's scope is "activities I created + activities/sessions in my assigned spaces".
