# CPA Assistant

AI assistant for CPA firms that reduces the compliance burden so accountants can spend more time on advisory work.

Scope, security rules, and engineering guardrails live in [CLAUDE.md](CLAUDE.md). Treat all client data as regulated taxpayer data (IRS Pub 4557, GLBA Safeguards Rule).

## Status

**M0 — Foundations & security scaffolding** ✅ Complete
- Multi-tenant architecture with PostgreSQL Row-Level Security
- Column-level encryption for PII
- PII redaction/tokenization layer
- Authentication with TOTP MFA
- Audit logging

**M1 — Data-entry automation** ✅ Complete
- Document upload with MIME validation and AV scanning
- OCR extraction from PDFs
- LLM-guided extraction with form schemas (W-2, 1099-NEC/INT/DIV/B/R, 1098, 1040-carryover, K-1)
- Anomaly detection (confidence thresholds, range checks, cross-field validation, duplicate detection, missing dependencies)
- Review UI with source-linked fields

**M2 — Dependency-tracking agent** ✅ Complete
- Auto-reminder creation when dependencies are created
- One-click client email via Postmark with idempotency
- Celery Beat scheduler with DST support and weekend/holiday skip rules
- Future dependency prediction based on client profile
- Time entry tracking for allotted-vs-actual dashboard

**M3 — Manual client reporting** ✅ Complete
- Draft reports with template-based generation
- Immutable report versions with amendment chain
- Per-firm skills documentation with proposal/approval workflow
- Learning loop capturing accountant edits

## Stack

- Backend: Django 5.1.4 + DRF 3.15.2 + Celery 5.4.0 (`backend/`)
- Frontend: Next.js (App Router) + Tailwind (`frontend/`)
- Agents: Python modules, Celery-invoked (`agents/`)
- DB: PostgreSQL 16 with Row-Level Security
- Doc storage: MinIO (S3-compatible)
- Email: Postmark (prod) / Mailhog (dev)
- LLM: Anthropic Claude (zero-retention, post-redaction only)

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Python 3.13+
- Node.js 18+
- Postmark server token (for email sending)

### Setup

1. **Clone and configure**:

```bash
cp backend/.env.example backend/.env
# Edit backend/.env with your values
```

2. **Start infrastructure**:

```bash
docker-compose up -d
```

3. **Install dependencies**:

```bash
cd backend
pip install -r requirements.txt
cd ../frontend
npm install
```

4. **Run migrations**:

```bash
cd backend
python manage.py migrate
```

5. **Seed realistic CPA data**:

```bash
python scripts/seed_data.py
```

This creates:
- 2 CPA firms
- 6 users (partner, senior accountant, staff per firm)
- 12 clients with realistic tax situations
- Documents (W-2s, 1099-INTs) with extracted fields
- Dependencies based on client tax situations
- Reminder schedules
- Time entries
- Draft reports
- Skills documentation

### Start the Application

```bash
# Backend API
cd backend
python manage.py runserver

# Frontend
cd frontend
npm run dev

# Celery worker (for async tasks)
cd backend
celery -A config worker -l info

# Celery beat (for scheduled reminders)
cd backend
celery -A config beat -l info
```

Access the application at `http://localhost:3000`

## Testing

### Run All Tests

```bash
PYTHONPATH=/Users/vaishnavideshmukh/Documents/Projects/CPA_Assistant/backend DJANGO_SETTINGS_MODULE=config.settings.dev python -m pytest tests/ -v
```

Expected: 59 tests passing (M0, M1, M2, M3)

### Run Specific Milestone Tests

```bash
# M0: Foundations
PYTHONPATH=/Users/vaishnavideshmukh/Documents/Projects/CPA_Assistant/backend DJANGO_SETTINGS_MODULE=config.settings.dev python -m pytest tests/unit/test_encryption.py tests/unit/test_redaction.py tests/integration/test_tenant_isolation.py -v

# M1: Data-entry automation
PYTHONPATH=/Users/vaishnavideshmukh/Documents/Projects/CPA_Assistant/backend DJANGO_SETTINGS_MODULE=config.settings.dev python -m pytest tests/unit/test_anomaly.py tests/unit/test_extraction_pipeline.py tests/integration/test_e2e_extraction.py tests/integration/test_missing_dependency.py -v

# M2: Dependency tracking
PYTHONPATH=/Users/vaishnavideshmukh/Documents/Projects/CPA_Assistant/backend DJANGO_SETTINGS_MODULE=config.settings.dev python -m pytest tests/integration/test_dependencies.py -v

# M3: Manual client reporting
PYTHONPATH=/Users/vaishnavideshmukh/Documents/Projects/CPA_Assistant/backend DJANGO_SETTINGS_MODULE=config.settings.dev python -m pytest tests/integration/test_reports.py -v
```

### Manual Testing Guide

See [docs/STARTUP_GUIDE.md](docs/STARTUP_GUIDE.md) for detailed instructions on testing all features manually.

See [docs/TESTING_GUIDE.md](docs/TESTING_GUIDE.md) for comprehensive testing procedures and checklists.

## Key Features

### M1: Document Intake & Extraction

- Upload W-2, 1099, and other tax forms
- AI-powered extraction with confidence scoring
- Automatic anomaly detection (range checks, duplicate detection, missing dependencies)
- Review UI with side-by-side source and extracted fields
- Edit tracking with audit logging

### M2: Dependency Tracking

- Track required documents per client
- Automated reminder emails with idempotency
- Recurring reminders with DST-aware scheduling
- Weekend and holiday skip rules
- Quiet hours configuration
- Time entry tracking for chasing effort
- Future dependency suggestions based on client profile

### M3: Client Reporting

- Generate tax summaries and engagement letters
- Draft → Finalize → Amendment workflow
- Immutable version history
- Per-firm skills documentation
- Learning loop from accountant edits
- PII safety checks on all generated content

## API Endpoints

- `POST /api/auth/login` - Login
- `POST /api/auth/totp/verify` - Verify TOTP
- `POST /api/documents/upload` - Upload document
- `GET /api/dependencies` - List dependencies
- `POST /api/dependencies/{id}/send-email` - Send reminder
- `GET /api/report-drafts` - List draft reports
- `POST /api/report-drafts/{id}/finalize` - Finalize report

## Security Non-negotiables

- No client PII in logs, prompts, or commits
- RLS on every tenant table
- Redact before LLM
- Audit every access
- Column-level encryption for PII
- Zero-retention LLM integration

## Project Structure

```
CPA_Assistant/
├── backend/                 # Django backend
│   ├── agents/            # AI agents (extraction, anomaly, dependency, reporting, learning)
│   ├── clients/           # Client management
│   ├── core/              # Core models (Firm, User, AuditLog, encryption, redaction)
│   ├── dependencies/      # M2: Dependency tracking
│   ├── documents/         # M1: Document management
│   ├── emails/            # Email adapters (Postmark)
│   ├── reports/           # M3: Reporting
│   └── scripts/           # Utility scripts (seed_data.py)
├── frontend/              # Next.js frontend
│   ├── app/               # App router pages
│   │   ├── intake/        # M1: Document intake
│   │   ├── dependencies/  # M2: Dependency management
│   │   └── reports/       # M3: Reports
│   └── lib/               # API client and utilities
├── agents/                # Shared agent modules
├── tests/                 # Unit and integration tests
└── docs/                  # Documentation
    ├── STARTUP_GUIDE.md
    └── TESTING_GUIDE.md
```

## Troubleshooting

### Database Connection Issues

```bash
docker-compose ps postgres
docker-compose restart postgres
```

### Redis Connection Issues

```bash
docker-compose ps redis
docker-compose restart redis
```

### Celery Not Processing Tasks

Ensure Celery worker is running with correct broker URL.

## License

Proprietary - All rights reserved.

