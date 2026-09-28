# ADR 0006 — Deployment approach: one container, same-origin SPA, managed PostgreSQL

- Status: accepted (evaluation phase); production hosting to be decided with the first paying school
- Date: 2026-09-28

## Decision

- A single container image runs Django (gunicorn) and serves the built React SPA and static
  files through WhiteNoise. API and frontend share one origin → no CORS, simpler cookies.
- PostgreSQL is external and managed (Supabase free project during the synthetic evaluation;
  EU-region managed PostgreSQL with backups/PITR for production). Local development uses the
  same PostgreSQL major version (17) via Docker Compose or portable binaries.
- Configuration comes only from environment variables validated at startup
  (`config/env.py`). Secrets are never committed.
- Migrations run as a separate release step with the owner role; the app runs with `ipa_app`.
- No paid resource is created without explicit approval (see FREE_SERVICES.md).
- Background work in v1 is limited to email sending after commit; a Postgres-backed job
  queue (e.g. Procrastinate) can be added without new infrastructure when needed.

## Consequences

- The modular monolith can later split workers or reporting into separate processes from the
  same codebase.
- Free-tier hosting is acceptable only for synthetic data (see
  `docs/operations/deployment.md` → "Production readiness gate").
