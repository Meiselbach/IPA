# CI workflow (pending activation)

`github-actions-ci.yml` is the complete CI pipeline (backend lint/types/tests with RLS on a
real PostgreSQL 17, isolation check, OpenAPI drift, dependency audit, frontend checks,
gitleaks secret scanning).

It lives here instead of `.github/workflows/` because the Git credential used to push this
repository does not have GitHub's `workflow` permission. To activate it, either:

1. Copy it in the GitHub web UI: *Add file → Create new file* →
   `.github/workflows/ci.yml`, paste the contents, commit; or
2. Give the credential the `workflow` scope (classic PAT) / "Workflows: read and write"
   (fine-grained PAT), then run `git mv ci/github-actions-ci.yml .github/workflows/ci.yml`,
   commit and push.

GitHub Actions minutes: unlimited for public repositories; 2,000 min/month on GitHub Free
for private ones (jobs stop at the limit unless a paid spending limit is set; default $0).
