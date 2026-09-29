# Reference realignment: `codex/upload-clean`

**Date:** 2026-09-29 · **Decision by:** product owner ("that should have been the main one").

Sessions 1–2 used the reference repository's `main` branch (last commit 2026-07-21). The
authoritative reference is the branch **`codex/upload-clean`** (last commit `fe9053a`,
2026-09-25). It contains 17 further commits and `IMPLEMENTATION_PLAN.md` with requirements
confirmed with the school on 2026-09-03. This document lists every functional difference and
how the new platform adopts it. Security architecture (school isolation, RLS, sessions,
deny-by-default permissions, audit) is unchanged.

Where the branch's plan and its latest code disagree, **the latest code wins** (it is newer),
and the difference is noted.

## 1. Scheduling model (largest change)

| `codex/upload-clean` | Before (sessions 1–2) | Adopted |
|---|---|---|
| Each **room** has a stable weekly timetable: `WeeklyScheduleSlot` = academic year × weekday × start time × room → **teacher**. Default Monday–Thursday, 11:45–13:15. | Each *activity* had weekday sessions; students placed an assignment in a weekday. | **WeeklySlot** (year, weekday, time slot, room, teacher). Admin edits it ("Horari setmanal"). |
| Students **book a room for a specific date** (occupancy %, teacher, full/available). The proposal can be left **pending** and chosen later. | Placement per weekday, attendance per date. | **Booking** (student, slot, date, proposal nullable). One booking per student per date and time. |
| The **teacher** takes attendance per date and, for bookings without a proposal, **picks the proposal** (an existing assignment in that room, or any available activity of that room, which creates the assignment). | Teacher marked attendance on placements. | Same. |
| Admin can **close a room** for a date/time (bookings cancelled, students notified) and set **per-date overrides**: cancel a slot or name a **substitute teacher** (students notified). | Session status OPEN/CANCELLED only. | **SpaceClosure** and **SlotOverride** with notifications `SCHEDULE_CANCELLED`, `TEACHER_SUBSTITUTION`. |
| Tutors decide **which rooms** each of their students may book ("Assignar aula"). | — | **StudentSpaceAccess**. When a student has no access rows, every room of their year is bookable (reference behaviour). |
| Booking a slot of another year's timetable is rejected; bookings in the past, in closed or full slots are rejected. | Capacity optional per school. | Capacity is always enforced for bookings (the booking UI is built around occupancy). |

**Deliberate deviation:** the reference stores a booking *without* a proposal as a weekly
`StudentSpacePlan` keyed by weekday (it reappears every week and is deleted after the first
attendance). Its UI, however, tells the student "Reserva creada per al *date*". The new platform
stores every booking **for one date**, which is what the UI promises and avoids phantom
occupancy in later weeks.

## 2. "A la carta" proposals

- Every **àmbit** has a permanent proposal **"A la carta — {àmbit}"** per academic year,
  created automatically when an àmbit or a year is created, renamed with the àmbit, and copied
  on promotion.
- It appears in "assignar propostes" like any other proposal.
- The reference's latest code only lets a teacher pick it in the room the activity is linked to,
  but àmbits created from the admin screen get an A la carta with no room, which can then never
  be used (reference bug). **Adopted:** an A la carta proposal can be chosen **in any room of
  its àmbit**, by that room's teacher ("utilizable con cualquier docente", plan 2026-09-03).

## 3. Roles

| Role | `codex/upload-clean` | Adopted |
|---|---|---|
| Student | Books room/date, may attach a proposal, cancels future bookings without attendance, sees history with hours per àmbit, downloads PDF/XLSX/CSV. | Same. |
| Teacher | Sees own slots (incl. substitutions), takes attendance, picks the proposal, creates assignments, marks Finalitzada/Tancada, removes bookings without attendance; creates own activities (draft → presented → in progress → finished). **Only teachers start an activity.** | Same. |
| Tutor | Sees all students of their year(s); own group highlighted, others labelled "Un altre tutor". For **own group**: open the record, export PDF/XLSX/CSV, assign rooms, book on the student's behalf. Edit academic data (name, IDALU, active/withdrawn) and move students between groups of their year. **Does not create or start assignments.** | Same, with the 2026-09-29 rule kept: tutors see the whole school, never another school. Creating/starting assignments is removed from the TUTOR system role (a school can still grant it through a custom role). |
| Admin | Everything, plus timetable, closures, substitutions, promotion, XLSX import, àmbits. | Same. |
| Tutor + teacher | Mode switcher "Tutoria / Docència". | Same. |

## 4. Statuses

- **Activities:** `DRAFT` (Esborrany) → `PROPOSED` (Presentada) → `IN_PROGRESS` (En curs, only a
  teacher) → `COMPLETED` (Acabada). Assignable while `PROPOSED` or `IN_PROGRESS`.
  (Previously `DRAFT/PUBLISHED/ARCHIVED`.) The plan also mentions "no Tancada state", but the
  latest code keeps it for *assignments*; the code is followed.
- **Assignments:** created directly as `IN_PROGRESS` (En curs), closed as `COMPLETED`
  (Finalitzada) or `INCOMPLETE` (Tancada). The separate `ASSIGNED` state is removed.
  `started_at` is set on the first attendance.

## 5. Records, hours and exports

- Hours count **only after attendance** and are grouped **per àmbit**. Minutes = slot duration,
  or the imported minutes.
- Student record: total hours, sessions attended, proposals grouped **by course level**
  (1r–4t ESO), sessions list.
- Exports per student: **PDF** (presentable), **XLSX** (sheets Alumnes, Historial, Expedient),
  **CSV**. Admin: CSV of every student.
- Admin **XLSX import** of the template (sheets Alumnes/Alumnos and Historial): creates or
  updates students and imported history rows; errors reported per row.
- **IDALU**: optional external student identifier, unique per school.

## 6. Academic years

- Groups have a **level** (1r ESO … 4t ESO).
- **Promotion** ("Tancar el curs i promocionar"): creates the next academic year, copies the
  weekly timetable and the A la carta proposals, creates next-level groups (tutor per group
  can be changed), moves students, finishes 4t ESO, and withdraws students marked as
  exceptions. History is kept.
- Late joiners / withdrawals: membership `joined_at`/`left_at` kept.

## 7. Interface

- Catalan UI (already ca/es/en here; es and en stay).
- Must work on **phone, tablet, desktop and projector**. Many users are on phones: mobile-first
  layouts, bottom-sheet dialogs, 44 px touch targets, no horizontal scrolling, week navigation
  (previous / current / next) everywhere.
- Colours are kept (school brand green `#3EA18C`, indigo accents, dark navigation); visual
  polish is allowed.

## 8. Not adopted (and why)

| Reference behaviour | Reason |
|---|---|
| Shared `password123` demo accounts; JWT in local storage | Security baseline (ADR 0002): generated demo password, server-side sessions. |
| Single-school database | Multi-school isolation (ADR 0003). |
| Hard delete of users/activities with their history | Records are kept (audit, history); deactivate/archive instead. |
| Unused pages `MisIPAs.tsx`, `ElegirFranja.tsx` | Not routed in the reference (dead code). |
