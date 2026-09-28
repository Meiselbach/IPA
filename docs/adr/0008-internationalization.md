# ADR 0008 — Internationalisation (Catalan first)

- Status: accepted
- Date: 2026-09-28

## Decision

- Catalan (`ca`) is the default and reference language. Spanish (`es`) and English (`en`)
  are supported by adding translation files only.
- **Frontend**: `react-i18next` with one JSON namespace per feature; no user-facing string is
  hard-coded in components. Dates and numbers use `Intl` with the active locale and the
  school's time zone.
- **Backend**: the API returns **stable error codes** (e.g. `enrollment.slot_taken`) plus
  structured parameters; the frontend translates them. Emails use Django's `gettext` with the
  user's preferred language (fallback: school default).
- **Data**: school-defined labels (àmbits, space types, role names) are school data entered
  in the school's language; notifications store a type + parameters, not rendered text.
- Language preference: user setting → school default → `ca`.
