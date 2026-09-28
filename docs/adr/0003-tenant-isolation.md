# ADR 0003 — School (tenant) isolation: shared schema + school_id + composite FKs + PostgreSQL RLS

- Status: accepted
- Date: 2026-09-28

## Context

Several public schools will share the platform. Data of one school must never be visible to
another. The reference application had no tenant concept.

| Option | Isolation | Operational cost | Fit |
|---|---|---|---|
| **Shared schema, `school_id` + RLS** | Logical, enforced twice (application + database) | Lowest: one migration run, one backup | Good with Django (session GUC per transaction) |
| Schema per school | Medium (search_path mistakes leak) | Migrations N times; risky with transaction poolers | Poor |
| Database per school | Strongest | N databases, N backups, N migrations | Reserved for a future premium tier |

## Decision

1. Every school-owned table has a non-null `school_id`.
2. Parent tables expose `UNIQUE (school_id, id)`; child tables add **composite foreign keys**
   `(school_id, parent_id) → parent(school_id, id)`, so the database rejects cross-school
   references even if application code is wrong.
3. **Row-Level Security** is enabled on every school-owned table with the policy
   `school_id = ipa_current_school()`, where the function reads the transaction-local
   setting `app.school_id`. Without a school context the policy matches **no rows**
   (fail closed).
4. The application connects as a **least-privilege role** (`ipa_app`: `NOSUPERUSER`,
   `NOBYPASSRLS`, not the table owner). Migrations run as a separate owner role
   (`ipa_owner`). At startup the app refuses to run in production if its role is a superuser,
   owns the tables, or can bypass RLS.
5. A request middleware opens one transaction per request and sets
   `set_config('app.school_id', <session school>, true)`; background jobs and commands use
   `school_context(school_id)`.
6. Application-level scoping is still mandatory (selectors filter by school and by
   object-level permissions); RLS is the safety net, not the only control.
7. Automated tests run API requests under the real `ipa_app` role and verify that users of
   school A get 404/empty results for school B objects, plus catalogue checks that every table
   with `school_id` has RLS enabled and a policy.

## Consequences

- Cross-school analytics are only possible for the owner role (platform operations).
- A single school can be restored from backup only through a scripted selective restore
  (documented in `docs/operations/backup-restore.md`).
- The design keeps a path to a dedicated database per school later (same code, one school).
