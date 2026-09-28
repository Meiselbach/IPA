# ADR 0005 — Migration strategy from the NestJS/Prisma reference

- Status: accepted
- Date: 2026-09-28

## Context

The reference repository (`IPA---Angeleta-Ferrer`) is a working student project with only
synthetic/test data in a free Supabase project. The new repository starts clean.

## Decision

1. **Rewrite, don't port**: the Python backend re-implements the behaviour documented in
   `docs/migration/feature-inventory.md`; unsafe or unmaintainable parts are redesigned
   (see `docs/migration/migration-matrix.md`).
2. **New schema, new tables**: Django owns its schema (`ipa_*` tables). The legacy Prisma
   tables are never altered by the new application.
3. **Data import is a tool, not a migration**: `manage.py import_legacy` reads the legacy
   database read-only, maps records into one school, and produces a validation report.
   - dry-run by default; `--commit` required to write;
   - legacy passwords are **never** imported; imported users are `INVITED` and must activate;
   - idempotent via a legacy-id mapping table;
   - rollback = delete the imported school (`manage.py delete_school --confirm`) or restore
     the pre-import backup.
4. **Cutover** (only after sign-off): backup → import into staging → verify → import into
   production → verify → freeze legacy → archive legacy tables with `pg_dump` → drop legacy
   tables in a later, separately approved step.
5. The React frontend is carried over and adapted to the new API contract (generated
   TypeScript client), keeping the visual design and workflows familiar.

## Consequences

- Legacy and new systems can coexist in one database during evaluation without interference.
- Destructive steps (dropping legacy tables) are explicitly out of scope until approved.
