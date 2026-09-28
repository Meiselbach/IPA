# ADR 0001 — Python framework: Django 5.2 LTS + Django Ninja

- Status: accepted
- Date: 2026-09-28

## Context

The product owner decided to move the backend and all business logic from NestJS/Prisma to
Python. The application is database-heavy (users, groups, activities, schedules, assignments,
attendance), needs authentication, sessions, CSRF protection, migrations, permissions and an
OpenAPI contract that a TypeScript client can be generated from. The team is small (one
developer initially).

Options considered:

| Option | Strengths | Weaknesses |
|---|---|---|
| **Django + Django Ninja** | Django's mature ORM, migrations, sessions, CSRF, password hashing and security middleware; Ninja adds typed Pydantic input/output schemas and OpenAPI 3.1 generation from type hints | Ninja community smaller than DRF |
| Django + DRF | Largest ecosystem, browsable API | Serializers are weakly typed; OpenAPI needs drf-spectacular; more boilerplate for explicit output schemas |
| FastAPI + SQLAlchemy + Alembic | Excellent typing and OpenAPI | Auth, sessions, CSRF, admin tooling and migrations integration must be assembled by hand — more security-critical code for a small team |

## Decision

Use **Django 5.2 LTS** (security support until April 2028) with **Django Ninja** for the HTTP API.

- Explicit Pydantic schemas are required for every request body and every response
  (prevents mass assignment and accidental over-exposure).
- Business rules live in `services.py` (commands) and `selectors.py` (queries) per domain
  module, never in API functions.
- Upgrade path: Django 6.2 LTS (expected April 2027) before 5.2 support ends.

## Consequences

- One mature framework provides most security primitives; custom security code is limited
  to tenancy, authorization policies, tokens and throttling, all of which are tested.
- Django admin is **not** exposed (it would bypass the authorization model); platform
  operations use audited management commands.
