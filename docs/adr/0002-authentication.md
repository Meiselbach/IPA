# ADR 0002 — Authentication: server-side sessions, activation and reset tokens

- Status: accepted
- Date: 2026-09-28

## Context

The reference application issued 8-hour JWTs stored in `localStorage`, embedded roles in the
token, had no revocation, let administrators choose users' passwords, and shipped a shared
test password. Users include minors who use shared school computers.

## Decision

1. **Server-side sessions** (Django database session backend). The browser holds only an
   opaque session id in an `HttpOnly`, `Secure` (outside local dev), `SameSite=Lax` cookie.
   Sessions expire after 8 h absolute and 2 h idle by default (configurable).
2. **CSRF**: Django CSRF protection on every state-changing request, including login
   (double-submit cookie `ipa_csrftoken` + `X-CSRFToken` header). Frontend and API are served
   from the same origin, so CORS stays disabled.
3. **Password hashing**: Argon2id (`argon2-cffi`), with PBKDF2 kept only as a fallback verifier.
   Django password validators (minimum length 10, common-password list, similarity, numeric).
4. **Account lifecycle**: administrators create or import users in `INVITED` state with an
   unusable password. The system issues a **single-use, expiring activation token**
   (random 256-bit value; only its SHA-256 hash is stored). The user chooses a password.
   Forgotten-password uses the same token mechanism with a shorter lifetime. Responses never
   reveal whether an email exists.
5. **Revocation**: each user has a `security_stamp` included in Django's session auth hash.
   Rotating it (password change/reset, deactivation, role change, "sign out everywhere")
   invalidates every other session immediately.
6. **Brute-force protection**: failed logins are throttled per (school, email) and per IP
   using hashed keys in the database cache (no plaintext emails stored in throttle keys).
7. **School context**: users are school-scoped; the login form carries the school slug
   (from the URL `/<school>/login`). A future subdomain-based deployment maps the host to
   the slug without backend changes.
8. **SSO** (Google Workspace / Microsoft 365 via OIDC) is a planned extension point, not part
   of v1. The account model (email + school + optional external subject id) allows adding it.

## Consequences

- No bearer tokens in browser storage; XSS cannot exfiltrate a reusable credential.
- Email delivery is required for activation/reset. Local development writes emails to files;
  deployments configure SMTP (see FREE_SERVICES.md).
- Teachers working at two schools need two accounts in v1 (documented limitation).
