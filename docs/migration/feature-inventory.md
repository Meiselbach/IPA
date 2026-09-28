# Feature inventory of the reference application

Source: `IPA---Angeleta-Ferrer` (NestJS 11 + Prisma 5 + React 19), inspected 2026-09-28.
All file references are relative to that repository. This inventory is the behavioural
baseline for the Python migration; see `migration-matrix.md` for what happens to each item.

## 1. Roles (reference)

`ALUMNO` (student), `DOCENTE` (teacher), `TUTOR` (group tutor), `ADMIN` (school administrator).
A user may hold several roles; users with TUTOR + DOCENTE switch between both dashboards
(`components/RoleModeSwitcher.tsx`).

## 2. Data model (Prisma, `ipa-backend/prisma/schema.prisma`)

| Model | Purpose | Notes |
|---|---|---|
| User | Login identity + profile (email, passwordHash, fullName, avatarUrl, isActive, deletedAt) | email globally unique; soft delete via deletedAt |
| Role / UserRole | Global role table + M:N | roles embedded in JWT |
| Course | School year ("2024-2025") with dates and `isActive` | named "course" but is an academic year |
| Group | Class group of a course with one tutor | |
| StudentGroup | Student ↔ group membership | |
| Space | Room with àmbit, type, capacity, location, availability | |
| SpaceTeacher | Teachers assigned to a room | drives the teacher dashboard |
| Activity | IPA proposal (title, description, àmbit, course, default space, status DRAFT/PUBLISHED/CLOSED, createdBy) | |
| ActivitySession | Weekly slot of an activity (dayOfWeek 0–4, start/end strings, trimester, space, instructor, status OPEN/CANCELLED) | auto-created Mon–Fri 11:45–13:15 on publish |
| IpaAssignment | Activity assigned to a student (status IN_PROGRESS/COMPLETED/INCOMPLETE, inProgressAt, closedAt, classCount, notes, assignedBy) | unique (student, activity) |
| Enrollment | Student placement of an assignment in a session (+ attendedAt) | unique (student, session), (assignment, session) |
| Notification | Per-user message (type, title, body, isRead, metadata) | created on assignment; **no UI consumed it** |

## 3. Backend endpoints (`/api/v1`)

| Endpoint | Roles (reference) | Behaviour |
|---|---|---|
| POST /auth/login | public | email+password → JWT + user |
| POST /auth/logout | any | no-op |
| GET /auth/me | any | profile + roles |
| GET/POST /users, GET/PUT/DELETE /users/:id | ADMIN | list, create (admin sets password, initial roles), edit (name, password, avatar, assigned spaces), soft delete |
| POST /users/:id/roles, DELETE /users/:id/roles/:roleId | ADMIN | grant/revoke role |
| GET /courses, GET /courses/:id | any | list with counts / detail with groups |
| POST/PUT/DELETE /courses | ADMIN | CRUD (hard delete) |
| GET /groups, GET /groups/:id | any | list / detail with students (names + emails) |
| POST/PUT/DELETE /groups, POST/DELETE /groups/:id/students | ADMIN | CRUD + membership |
| GET /spaces, GET /spaces/:id | any | with teachers (names + emails) |
| POST/PUT/DELETE /spaces | ADMIN | CRUD |
| GET /activities, GET /activities/:id | any | all activities incl. drafts |
| POST/PUT /activities, PATCH /activities/:id/status | DOCENTE, ADMIN | create draft (space required), edit (regenerates weekday sessions), publish (creates Mon–Fri sessions) / archive |
| DELETE /activities/:id | ADMIN | only without assignments |
| GET/POST /activities/:id/sessions | any / DOCENTE, ADMIN | list / create session |
| GET /sessions, GET /sessions/:id | any | **all sessions with enrolled students, emails and notes** |
| PUT/DELETE /sessions/:id | DOCENTE, ADMIN | edit / delete when empty |
| POST /assignments | DOCENTE, TUTOR, ADMIN | assign published activity to a student + notification |
| POST /assignments/assign-to-session | ADMIN | create/reuse assignment and place into a session |
| GET /assignments/teacher-spaces | DOCENTE, ADMIN | assignments linked to the teacher's spaces |
| GET /assignments/:id, GET /assignments/student/:id | any (IDOR) | detail / full history of a student |
| PATCH /assignments/:id/complete, /incomplete | DOCENTE, ADMIN | close |
| PATCH /assignments/:id/in-progress | DOCENTE, TUTOR, ADMIN | mark started, optional classCount+1 |
| POST /enrollments | ALUMNO | place assignment in a session |
| POST /enrollments/place | ALUMNO | place in (day, 11:45) creating the session if missing |
| PUT /enrollments/:id | ALUMNO | move to another session (unused by UI) |
| DELETE /enrollments/:id | ALUMNO (ADMIN always 403 – bug) | remove placement |
| DELETE /enrollments/assignment/:id | ALUMNO | remove all placements of an assignment (unused by UI) |
| PATCH /enrollments/:id/attendance | DOCENTE, ADMIN | toggle attended; optionally affects classCount/inProgressAt |
| GET /enrollments/schedule/:studentId | any (IDOR) | weekly schedule |
| GET /notifications, PATCH /:id/read, PATCH /read-all | any (own) | |
| GET /reports/dashboard | ADMIN | totals and status breakdowns |
| GET /reports/students-without-ipa | TUTOR, ADMIN | students with no IN_PROGRESS assignment (whole school) |
| GET /reports/export/csv | ADMIN | all assignments as CSV |

## 4. Frontend journeys (`ipa-frontend/src`)

**Login** (`pages/auth/Login.tsx`): email/password, redirect by role; shows the shared dev credentials.

**Student** (`pages/alumno/Dashboard.tsx`)
- *My timetable*: 5 weekday columns × one IPA block (11:45–13:15). Click an empty day → choose one
  of the open assignments (proposal or in progress) → placement; shows occupancy
  `enrolled/capacity`. Remove placement. One placement per day. Week selector (-1/0/+1) only
  changes the displayed dates.
- Side panel: in-progress assignments with classes done / planned.
- *History*: assignments grouped by status (Proposal, In progress, Finished, Closed) with
  dates and counters; filters by "course" (1r–4t ESO parsed from group names) and trimester
  (computed from dates with an Easter rule, `utils/historyFilters.ts`).

**Teacher** (`pages/docente/Dashboard.tsx`)
- *Activities*: schedule board of the teacher's assigned spaces × weekdays; open a space/day →
  proposals → roster of enrolled students with status and an "attended" checkbox.
- *Follow-up*: students with assignments in the teacher's spaces; search; per-student history
  with the same filters; buttons *Finished* / *Closed*; counters (classes, attendances).

**Tutor** (`pages/tutor/Dashboard.tsx`)
- *IPA timetable*: whole-school board; per space/day list of present students with a presence
  checkbox (does not count as a class).
- *Students*: tutees across the tutor's groups, group filter, search, per-student history.
- *Assign*: assign a published activity to a tutee; *Start*: move an assigned proposal to
  "in progress".

**Administrator** (`components/AdminLayout.tsx`, `pages/admin/*`)
- *Dashboard*: totals (users, assignments, activities, spaces) and status breakdowns.
- *Users*: list/search, create (name, email, password, avatar URL, roles, "curso"/"promoció"
  – silently ignored by the backend), edit (name, password, avatar, assigned spaces),
  delete, grant/revoke roles.
- *Students & courses*: read-only view of groups per course with students (no create/edit UI).
- *Activities*: list, create/edit draft (title, àmbit from a fixed list of 5, course, space,
  description), publish, archive; *Assign IPA* (group → student → published activity + notes);
  *Follow-up* table per group with complete/incomplete.
- *Spaces*: CRUD with àmbit (fixed list), type (fixed list), capacity, location, availability.
- *Reports*: CSV export; list of students without an active IPA with search.

Dead code: `pages/alumno/ElegirFranja.tsx`, `pages/alumno/MisIPAs.tsx`, `AppController`,
`pages/auth/forma` (Figma CSS dump).

## 5. Business rules (reference)

1. Only PUBLISHED activities can be assigned; a student can have each activity once.
2. Only users with the student role can receive assignments.
3. Publishing requires a space; publishing/editing generates sessions Mon–Fri 11:45–13:15.
4. Archived (CLOSED) activities cannot be edited; activities with assignments cannot be deleted.
5. Students can place only their own assignments that are still open, only in the 11:45 block,
   at most one placement per weekday; the same assignment can be placed on several days.
6. Closed assignments cannot be re-placed, un-placed or have attendance changed.
7. Teacher attendance: first attendance sets `inProgressAt` and increments `classCount`;
   un-marking decrements. Tutor presence checks do not affect counters.
8. Display status "assigned/proposal" = IN_PROGRESS without `inProgressAt` (or legacy note text).
9. Sessions with enrollments cannot be deleted.
10. "Students without IPA" = students without any IN_PROGRESS assignment.
11. Notification `IPA_ASSIGNED` is created for the student when an assignment is created.
