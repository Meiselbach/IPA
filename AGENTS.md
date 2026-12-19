# Rules for AI coding agents (and everyone else)

This project is built with AI coding agents (Claude Code) under human review. These rules apply
to every session. Read `README.md`, `docs/adr/` and the latest checkpoint in
`docs/project/progress-log.txt` before changing anything.

## Commands

```bash
# backend (Python 3.14 via uv, PostgreSQL 17 with the roles from db/bootstrap-roles.sql)
cd backend
uv run ruff check . && uv run ruff format --check .
uv run mypy .
uv run pytest --cov --cov-fail-under=85   # needs the database
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py check_isolation

# frontend
cd frontend
npm run typecheck && npm run lint && npm test && npm run build
```

All of them must pass before a commit. `ci/github-actions-ci.yml` runs the same checks.

## Architecture rules

- One Django app per domain under `backend/ipa/`. Inside an app: `api.py` (Ninja router and
  request/response schemas) → `services.py` (business rules, multi-step writes, audit events)
  → `selectors.py` (reads scoped to what the caller may see) → `models.py`. Keep routers thin:
  a one-field update may stay in `api.py`, anything with rules goes in a service.
- Every endpoint is deny-by-default: `@requires(Perm.…)` or an explicit `@public`. New
  permissions go in `ipa/core/permissions.py` and in `docs/security/authorization-matrix.md`.
- Every school-owned table has `school_id`, a row-level-security policy and same-school
  foreign keys (ADR 0003). A new table needs all three plus a test in `tests/test_isolation_*`.
- Another school's objects are 404, never 403. Out-of-scope actions on visible objects are 403
  with a specific error code that has a Catalan translation.
- Migrations: always a new file; never edit an applied one.
- API changes: `manage.py export_openapi --output ../frontend/openapi.json`, then
  `npm run api:generate`. The frontend only calls the API through the generated client.
- User-facing text goes in all three locale files (ca, es, en); tests check key parity.

## Way of working

- Bugs: write the failing test first, then fix.
- Small commits with a message that says what changed and why.
- End each session with a checkpoint in `docs/project/progress-log.txt` and
  `docs/project/backlog.yaml`. Say what you ran and what you could **not** verify.
- A significant decision gets an ADR in `docs/adr/`.
- Ask before creating any external resource (cloud project, database, deployment, paid service).

## Data and secrets

- No real personal data anywhere: not in code, tests, fixtures, logs, or prompts (ADR 0007).
  The platform handles minors' data. Use `seed_demo` synthetic data only.
- Never read, print or paste `backend/.env` or `backend/.local/demo-credentials.txt`.
- No secrets in the repository; configuration comes from environment variables
  (`backend/.env.example` lists them).
- No AI feature in the product without going through ADR 0007 first.
