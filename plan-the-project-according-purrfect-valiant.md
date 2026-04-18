# CPA Assistant — Project Plan

## Context

Greenfield project. The repo currently holds only [CLAUDE.md](/Users/vaishnavideshmukh/Documents/Projects/CPA_Assistant/CLAUDE.md) and [ScopeAndFeatures.pdf](/Users/vaishnavideshmukh/Documents/Projects/CPA_Assistant/ScopeAndFeatures.pdf). Mission: move small/mid-size CPA firms' time from **compliance** (data entry, document chasing, form prep) toward **advisory** work, while treating every byte of client data as regulated taxpayer data (IRS Pub 4557, GLBA Safeguards Rule).

This plan covers the three in-scope feature areas from CLAUDE.md — **data-entry automation**, **dependency-tracking agent**, **manual client reporting** — and nothing else. The "EXTRA FEATURES" block in the PDF is explicitly out of scope.

## Stack (confirmed)

- **Frontend**: Next.js (App Router) + Tailwind — directory `frontend/`
- **Backend**: Django + DRF + Celery — directory `backend/`
- **Agents**: Python modules invoked as Celery tasks — directory `agents/` (shared library imported by `backend/`)
- **LLM**: Anthropic Claude via zero-retention endpoint with BAA/DPA in place (PII only sent after redaction)
- **DB**: PostgreSQL with Row-Level Security for tenant isolation + `pgcrypto`/KMS-wrapped column encryption for PII fields
- **Doc storage**: MinIO (S3-compatible, self-hosted) with server-side encryption + signed URLs
- **Email**: Postmark (transactional, verified domain with SPF/DKIM/DMARC, delivery webhooks into audit log) — finalize Postmark vs SendGrid before Milestone 3
- **Orchestration**: Celery workers inside Django; Redis for broker + cache
- **Authentication**: Django auth + django-allauth; SSO hook (SAML/OIDC) deferred but interface-ready

## Target repo layout

```
CPA_Assistant/
├── CLAUDE.md
├── ScopeAndFeatures.pdf
├── docker-compose.yml            # postgres, redis, minio, mailhog (dev only)
├── .env.example                  # no real secrets; real secrets via vault
├── .gitignore                    # excludes data/, *.csv, *.pdf client docs, .env*
├── frontend/                     # Next.js + Tailwind
│   ├── app/
│   │   ├── (auth)/               # login, MFA
│   │   ├── clients/              # client list, detail, documents
│   │   ├── intake/               # document upload + prefill review
│   │   ├── dependencies/         # dependency tracker + reminder config
│   │   ├── reports/              # summary/report review + finalize
│   │   └── admin/                # firm settings, exec dashboards
│   ├── components/               # shared UI (no PII in analytics hooks)
│   └── lib/api.ts                # typed client against Django API
├── backend/
│   ├── config/                   # Django settings (dev/stage/prod split)
│   ├── core/                     # tenancy, auth, audit, encryption helpers
│   │   ├── models.py             # Firm, User, AuditLog (append-only)
│   │   ├── middleware.py         # sets firm_id in pg session var for RLS
│   │   ├── encryption.py         # envelope encryption helpers
│   │   └── redaction.py          # PII tokenization/de-tokenization
│   ├── clients/                  # Client, Engagement, TaxYear models
│   ├── documents/                # Document, ExtractedField, SourceRegion
│   ├── dependencies/             # Dependency, Reminder, ReminderSchedule
│   ├── reports/                  # ReportDraft, ReportVersion, skills.md store
│   ├── emails/                   # outbound adapter (Postmark) + templates
│   ├── api/                      # DRF viewsets (scoped per firm_id)
│   └── tasks/                    # Celery entrypoints -> agents/
├── agents/
│   ├── extraction/               # OCR + schema-guided LLM extraction
│   ├── anomaly/                  # confidence thresholds, range checks
│   ├── dependency/               # missing + future dependency detection
│   ├── reporting/                # summary generation
│   ├── learning/                 # skills.md updater from accountant edits
│   └── prompts/                  # versioned, PII-free prompt templates
└── tests/
    ├── unit/
    ├── integration/              # real Postgres + MinIO via docker-compose
    └── fixtures/                 # SYNTHETIC data only (SSN 000-00-0000 style)
```

## Milestones (incremental, each independently shippable)

### M0 — Foundations & security scaffolding
Nothing user-facing ships; every later feature depends on this being solid.
- Repo skeleton, `.gitignore` hardening, `.env.example`, `docker-compose.yml` (Postgres, Redis, MinIO, Mailhog).
- Django project + `core` app: `Firm`, `User`, `AuditLog` (append-only, own schema, read-only for app role).
- Tenancy: middleware sets `SET LOCAL app.firm_id = ...` each request; Postgres RLS policies on every tenant table using that session var. Test: attempting cross-firm read returns zero rows even with a crafted ORM query.
- Column-level encryption helpers in [backend/core/encryption.py](backend/core/encryption.py) backed by a KMS provider interface (dev impl uses a local key; prod contract documented).
- PII redaction/tokenization layer in [backend/core/redaction.py](backend/core/redaction.py) — the only allowed path for getting text to the LLM.
- Auth: email+password + TOTP MFA; session cookies `Secure`, `HttpOnly`, `SameSite=Lax`; CSRF on all mutating endpoints.
- Logging: structured JSON logs with a `pii_safe=True` assertion hook in CI; secret scanner pre-commit.
- Next.js shell with auth flow; Tailwind config; typed API client.
- CI: lint (ruff, eslint), type-check (mypy, tsc), tests, `detect-secrets`, dependency audit (`pip-audit`, `npm audit --production`).
- Tests: tenant isolation (parameterized across every model), redaction round-trip, audit-log append-only enforcement, secret-scan on fixtures.

### M1 — Data-entry automation (scope §1)
Goal: accountant uploads a client's W-2 / 1099 / statement, agent returns a prefilled, source-linked, flagged review screen.
- `documents` app: `Document` (encrypted blob in MinIO, metadata row in DB), `ExtractedField` (value, confidence, source doc + page + bbox), `Flag` (reason enum: low_confidence, range_anomaly, id_mismatch, duplicate, missing_dependency).
- Upload endpoint: signature/authentication, MIME sniff + size cap + AV scan hook before the bytes touch durable storage.
- Extraction pipeline as a Celery task calling `agents/extraction/`:
  1. OCR (server-side, inside trust boundary) → structured text.
  2. Redaction pass → tokens replace SSN/EIN/DOB/account numbers in whatever is sent to Claude.
  3. Schema-guided LLM call per form type (W-2, 1099-NEC/INT/DIV/B/R, 1098, 1040-carryover, K-1).
  4. De-tokenize inside trust boundary only; persist fields + confidences + bbox.
- Anomaly + flagging in `agents/anomaly/` (pure code, not LLM):
  - Confidence threshold per field (configurable per firm).
  - Range checks (e.g., W-2 Box 1 ≥ 0, reasonable ceiling).
  - Cross-field checks (Box 3/5 vs 1 within SS-wage-base rules for the year).
  - Duplicate detection (same EIN + tax year + amount already ingested).
  - **Missing dependency**: diff against prior-year return's form inventory; flag anything referenced last year but absent this year.
- Review UI: side-by-side extracted fields ↔ source PDF region; accept/edit/reject per field; every accountant edit writes to audit log and feeds `agents/learning/`.
- Tests: confidence threshold boundaries, range checks, cross-year missing-dependency detection using synthetic priors, end-to-end ingest with a synthetic W-2 fixture.

### M2 — Dependency-tracking agent (scope §2)
- Models: `Dependency` (client_id, kind, tax_year, status, due_at, notes), `Reminder` (dependency_id, kind: one_shot|recurring, next_fire_at, cadence), `ReminderSchedule` (cron expr, timezone, quiet hours), `TimeEntry` (dependency_id, accountant_id, started_at, ended_at, activity).
- **2.a Auto-reminders**: when `Dependency` is created, `Reminder` row auto-materializes using firm-level default cadence; overrideable per dependency.
- **2.b One-click client email**: templated request email (no PII beyond client's own name + requested doc kind), sent via Postmark, logged in audit log. Unsubscribe/opt-out compliant; per-client email preferences honored.
- **2.c Cron-style recurring reminders**: Celery Beat scheduler reads `ReminderSchedule`; DST-safe using pytz/zoneinfo; weekend/holiday skip rules configurable.
- **2.d Future dependency prediction**: `agents/dependency/future.py` — given client profile + prior engagements, suggests likely-needed future items (e.g., Q4 bank statements for Schedule C clients). Suggestions require accountant approval before becoming `Dependency` rows.
- **2.e Allotted-vs-actual tracking**: `TimeEntry` captures chasing time (started on reminder open / stopped on doc received). Exec dashboard shows margin delta per client and per accountant. No LLM arithmetic — all rollups in SQL.
- Idempotency keys on every reminder send so retries don't double-send.
- Tests: DST transition, weekend/holiday skip, idempotent send under retry storm, cross-tenant reminder isolation, time-entry rollup correctness.

### M3 — Manual client reporting (scope §3)
- `reports` app: `ReportDraft` (client_id, template, content, status), `ReportVersion` (immutable, author, generated_at, hash), `SkillsDoc` (per-firm `skills.md`-style memory, versioned).
- Summary/report generation: templated prompts in `agents/reporting/` that consume only structured DB data (already redacted or detokenized inside boundary). Every report marked **Draft — Pending Accountant Review** until the accountant confirms.
- Finalize action: creates an immutable `ReportVersion` snapshot; subsequent changes are amendments, not edits.
- **Learning loop** (`agents/learning/`): captures accepted vs. edited fields from M1 and accepted vs. rewritten passages from M3; periodically proposes a `SkillsDoc` update for accountant approval (never auto-applied). `skills.md` is stored in DB, not on disk, and scoped per firm.
- Tests: draft/final transition is one-way, amendment chain preserves history, skills update is proposal-only, no PII leaks into `SkillsDoc` (assertion in the generator).

### M4 — Hardening before any pilot
- Penetration-test pass on auth, tenancy, upload.
- Backup + restore drill; KMS key rotation drill.
- Retention policy runner (firm-configurable, default 7y for tax records); hard-delete job for deletion requests; both exercised in tests.
- Incident response runbook + audit-log export tooling.
- Dependency SBOM + vulnerability dashboard.

## Critical files to create (first wave, M0)

- `backend/core/models.py` — `Firm`, `User`, `AuditLog`
- `backend/core/middleware.py` — RLS session var setter
- `backend/core/encryption.py` — envelope encryption helpers
- `backend/core/redaction.py` — PII tokenize/de-tokenize
- `backend/config/settings/*.py` — dev/stage/prod split, secrets via env+vault
- `backend/api/` — DRF base viewsets that require `firm_id` scoping
- `frontend/app/(auth)/` — login + MFA flow
- `frontend/lib/api.ts` — typed client with CSRF + session handling
- `docker-compose.yml`, `.env.example`, `.gitignore`
- `tests/integration/test_tenant_isolation.py`
- `tests/unit/test_redaction.py`
- `.github/workflows/ci.yml` — lint/type/test/secret-scan/dep-audit

No code is to be reused from outside the repo (greenfield). All named libraries (Django, DRF, Celery, pypdf/unstructured for OCR glue, anthropic SDK, boto3 for MinIO, postmark-python) must be pinned and reviewed before adoption per CLAUDE.md rule 11.

## Verification (end-to-end, per milestone)

- **M0**: spin up `docker-compose up`, run `pytest backend/ -k tenant_isolation` — all tests green; `detect-secrets` clean; CI green.
- **M1**: upload a synthetic W-2 PDF via the Next.js intake page; verify prefilled fields, confidence flags, source highlight; confirm no PII in any log line (`grep -r` on log sink after run, all hits are opaque IDs).
- **M2**: create a `Dependency`, confirm reminder auto-created; click "Email client" — Mailhog (dev) receives email with no PII beyond name + doc kind; set daily recurring at 9am Pacific through a DST boundary and assert fire times.
- **M3**: generate a client summary draft, edit a passage, finalize; confirm `ReportVersion` is immutable (DB constraint blocks update); verify `SkillsDoc` proposal appears for firm admin review.
- **M4**: run retention job on a synthetic firm with 8-year-old records — confirm deletion; trigger KMS rotation — confirm all subsequent reads/writes use the new key while historical reads still succeed.

## Out of scope for this plan (explicit)

Per CLAUDE.md, do not build or scaffold: legislative-change tracking, tribal-knowledge/ghost-meeting capture, client-history cleanup & retention insights, accountant workload distributor, high-value-client ranking. If these come up during implementation, stop and re-confirm scope.

## Open decisions before M3 starts

- Postmark vs SendGrid (pick one; both meet requirements — Postmark preferred for simpler transactional + clearer event webhooks).
- Whether to add SSO (SAML/OIDC) in M0 or defer to post-pilot. Current plan: defer, but keep the `User` model and auth middleware SSO-ready.
