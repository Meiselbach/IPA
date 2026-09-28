# ADR 0007 — Boundaries for future AI capabilities

- Status: accepted (no AI features in v1)
- Date: 2026-09-28

## Context

AI features may be requested later (e.g. suggesting activities). The platform processes
minors' educational data. Under the EU AI Act, AI systems used to assign persons to
educational activities or evaluate learning outcomes can be **high-risk** (Annex III(3)),
which brings significant obligations. This requires professional confirmation before any
such feature is built.

## Decision

1. No AI feature ships in v1, and no personal data is sent to AI providers.
2. Any future AI feature lives in a separate module (`ipa/ai/`) behind:
   - a per-school feature flag, off by default;
   - a data-minimisation adapter that receives only pseudonymised or aggregated data;
   - audit events for every AI invocation;
   - human decision-making: AI output is advisory, never an automatic assignment or grade.
3. Before implementation: DPIA update, AI Act classification by a qualified professional,
   supplier DPA with EU data residency and no training on customer data.
4. Real student data must never be used in prompts during development, testing or support.
