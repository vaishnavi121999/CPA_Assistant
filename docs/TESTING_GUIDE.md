# CPA Assistant - Testing Guide

This guide explains how to test all features of the CPA Assistant application comprehensively.

## Running Tests

### Run All Tests

```bash
cd /Users/vaishnavideshmukh/Documents/Projects/CPA_Assistant
PYTHONPATH=/Users/vaishnavideshmukh/Documents/Projects/CPA_Assistant/backend DJANGO_SETTINGS_MODULE=config.settings.dev python -m pytest tests/ -v
```

### Run Specific Test Suites

```bash
# M0: Foundations (tenant isolation, encryption, redaction)
PYTHONPATH=/Users/vaishnavideshmukh/Documents/Projects/CPA_Assistant/backend DJANGO_SETTINGS_MODULE=config.settings.dev python -m pytest tests/unit/test_encryption.py tests/unit/test_redaction.py tests/integration/test_tenant_isolation.py -v

# M1: Data-entry automation (extraction, anomaly detection)
PYTHONPATH=/Users/vaishnavideshmukh/Documents/Projects/CPA_Assistant/backend DJANGO_SETTINGS_MODULE=config.settings.dev python -m pytest tests/unit/test_anomaly.py tests/unit/test_extraction_pipeline.py tests/integration/test_e2e_extraction.py tests/integration/test_missing_dependency.py -v

# M2: Dependency tracking
PYTHONPATH=/Users/vaishnavideshmukh/Documents/Projects/CPA_Assistant/backend DJANGO_SETTINGS_MODULE=config.settings.dev python -m pytest tests/integration/test_dependencies.py -v

# M3: Manual client reporting
PYTHONPATH=/Users/vaishnavideshmukh/Documents/Projects/CPA_Assistant/backend DJANGO_SETTINGS_MODULE=config.settings.dev python -m pytest tests/integration/test_reports.py -v
```

## Feature Testing Guide

### M0: Foundations

#### Tenant Isolation Tests

1. **Cross-firm document reads**:
   - Creates two firms with different RLS contexts
   - Attempts to read documents from another firm
   - Verifies zero rows are returned

2. **Cross-firm insert attempts**:
   - Tries to insert data for a different firm
   - Verifies RLS policy blocks the insert

3. **Audit log append-only**:
   - Attempts to update audit log entries
   - Verifies updates are blocked

#### Encryption Tests

1. **Round-trip encryption**:
   - Encrypts a value
   - Decrypts it back
   - Verifies original value is recovered

2. **AAD binding**:
   - Encrypts with one ID
   - Attempts to decrypt with another ID
   - Verifies decryption fails

3. **Ciphertext versioning**:
   - Encrypts a value
   - Verifies version prefix is present

#### Redaction Tests

1. **PII redaction**:
   - Redacts SSN, EIN, email, phone, DOB
   - Verifies tokens replace PII

2. **Detokenize round-trip**:
   - Redacts text
   - Detokenizes back
   - Verifies original PII is recovered

3. **PII safety assertion**:
   - Tests with safe content (passes)
   - Tests with SSN pattern (fails assertion)

### M1: Data-entry Automation

#### Extraction Pipeline Tests

1. **Typed fields with minor units**:
   - Extracts monetary values
   - Verifies amounts are in cents (integers)

2. **Prompt never contains raw PII**:
   - Runs extraction pipeline
   - Verifies prompt contains only tokens

3. **Detokenize maps tokens back to PII**:
   - Redacts then detokenizes
   - Verifies correct mapping

4. **Empty OCR marks result failed**:
   - Runs pipeline with empty OCR
   - Verifies failure is handled

#### Anomaly Detection Tests

1. **Low confidence flagged at threshold**:
   - Tests at 0.80 threshold (exact boundary)
   - Verifies flag is raised

2. **Range anomaly catches negative**:
   - Tests negative W-2 wages
   - Verifies anomaly is flagged

3. **SS wage base cap 2025**:
   - Tests wages exceeding 2025 SS base ($168,600)
   - Verifies anomaly is flagged

4. **Medicare less than wages**:
   - Tests Medicare tax > wages
   - Verifies anomaly is flagged

5. **Duplicate detection**:
   - Attempts to create duplicate document
   - Verifies constraint blocks it

6. **Missing dependency detection**:
   - Has prior year W-2
   - Missing current year W-2
   - Verifies missing dependency is flagged

#### E2E Extraction Tests

1. **W-2 extraction with synthetic fixture**:
   - Creates mock W-2 with all 10 fields
   - Runs extraction pipeline
   - Verifies all fields are extracted correctly

2. **W-2 with low confidence fields**:
   - Mocks LLM to return low confidence
   - Verifies flags are raised

3. **W-2 with range anomaly**:
   - Mocks LLM to return invalid values
   - Verifies anomaly is flagged

### M2: Dependency Tracking

#### Auto-Reminder Creation Tests

1. **Reminder created on dependency**:
   - Creates a new dependency
   - Verifies one-shot reminder is auto-created
   - Verifies idempotency key is set

#### Tenant Isolation Tests

1. **Reminder isolation across firms**:
   - Creates dependencies in different firms
   - Verifies reminders are isolated

#### Skip Rules Tests

1. **Weekend skip rule**:
   - Tests Saturday (should skip)
   - Tests Monday (should not skip)

2. **Quiet hours skip rule**:
   - Tests during quiet hours (9 AM - 5 PM)
   - Tests before quiet hours (8 AM)
   - Tests after quiet hours (6 PM)

3. **DST transition handling**:
   - Tests calculation across DST boundary
   - Verifies correct time calculation

4. **Idempotency key uniqueness**:
   - Creates reminder with idempotency key
   - Attempts duplicate with same key
   - Verifies integrity error is raised

#### Time Entry Tests

1. **Time entry rollup**:
   - Creates time entry with start/end times
   - Verifies duration is calculated correctly
   - Verifies SQL rollup works

#### Future Prediction Tests

1. **Future dependency prediction**:
   - Creates client profile with Schedule C
   - Runs prediction
   - Verifies bank statements are suggested

### M3: Manual Client Reporting

#### Draft/Final Tests

1. **Draft/final transition one-way**:
   - Creates draft report
   - Finalizes it
   - Attempts to finalize again (should fail)
   - Verifies status changed to finalized

2. **Amendment chain preserves history**:
   - Finalizes draft
   - Creates amendment
   - Verifies amendment_of reference
   - Verifies both versions exist

#### SkillsDoc Tests

1. **Skills doc proposal only**:
   - Creates proposed skills doc
   - Approves it
   - Verifies status changes to active
   - Verifies approval metadata is set

2. **Skills doc version monotonic**:
   - Creates version 1
   - Creates version 2
   - Attempts duplicate version 2 (should fail)

3. **PII safety assertion**:
   - Tests safe content (passes)
   - Tests with SSN pattern (fails)

#### Report Generation Tests

1. **Report generation**:
   - Generates tax summary report
   - Verifies structure and content

#### Learning Loop Tests

1. **M3 learning capture**:
   - Captures report edit
   - Verifies edit is recorded

2. **Skills proposal generation**:
   - Provides learning events
   - Generates proposal
   - Verifies proposal includes analysis

## Manual Testing Checklist

### Pre-Testing Setup

- [ ] Start Docker services: `docker-compose up -d`
- [ ] Install dependencies: `pip install -r requirements.txt`
- [ ] Run migrations: `python manage.py migrate`
- [ ] Seed data: `python scripts/seed_data.py`
- [ ] Start backend: `python manage.py runserver`
- [ ] Start frontend: `cd frontend && npm run dev`
- [ ] Start Celery worker: `celery -A config worker -l info`
- [ ] Start Celery beat: `celery -A config beat -l info`

### M1 Manual Testing

#### Document Upload Flow

1. Navigate to `http://localhost:3000/intake`
2. Select client "john_smith" from dropdown
3. Upload a W-2 PDF (use test fixture if available)
4. Wait for extraction to complete
5. Review extracted fields:
   - Employer EIN: 12-3456789
   - Employer Name: ACME Corporation
   - Box 1 Wages: $125,000.00
6. Verify no flags are raised (if data is valid)

#### Anomaly Detection

1. Upload document with invalid data:
   - W-2 with negative wages
   - W-2 with wages exceeding SS base
2. Verify red flags appear in UI
3. Verify flag reason is displayed
4. Verify flag can be accepted or rejected

#### Review and Edit

1. Navigate to document detail page
2. Edit a field (e.g., change wages)
3. Save changes
4. Verify audit log entry is created
5. Verify edit is persisted

### M2 Manual Testing

#### Dependencies Management

1. Navigate to `http://localhost:3000/dependencies`
2. View list of seeded dependencies
3. Verify client names and dependency types
4. Verify due dates are displayed correctly

#### Send Reminder Email

1. Click "Send Email" on a dependency
2. Verify success message appears
3. Check Mailhog at `http://localhost:8025`
4. Verify email content includes:
   - Client name
   - Dependency kind
   - Tax year
   - Request for document

#### Time Entry Tracking

1. Start time entry on a dependency
2. Perform work (chasing client)
3. Stop time entry
4. Verify duration is calculated
5. Verify entry appears in dashboard

#### Future Dependency Prediction

1. Navigate to a client with Schedule C
2. View suggested future dependencies
3. Verify bank statements are suggested
4. Approve a suggestion
5. Verify it becomes a real dependency

### M3 Manual Testing

#### Create Draft Report

1. Navigate to `http://localhost:3000/reports`
2. Click "New Report"
3. Select client "john_smith"
4. Select template "tax_summary"
5. Click "Generate"
6. Review generated content
7. Edit if necessary
8. Save as draft

#### Finalize Report

1. Open draft report
2. Review content
3. Click "Finalize"
4. Verify version is created
5. Verify draft status changes to "finalized"
6. Verify version cannot be edited

#### Amend Report

1. Open finalized report
2. Click "Amend"
3. Edit content
4. Save amendment
5. Verify amendment chain is displayed
6. Verify original version is preserved

#### Skills Documentation

1. Navigate to skills docs section
2. View current active skills
3. Review proposed updates
4. Click "Approve" on a proposal
5. Verify proposal becomes active
6. Verify approval metadata is set

## Test Data Verification

### Verify Seeded Data

```bash
# Connect to database
docker exec -it cpa-postgres psql -U cpa_app -d cpa

# Check firms
SELECT COUNT(*) FROM firm;
-- Expected: 2

# Check users
SELECT COUNT(*) FROM core_user;
-- Expected: 6

# Check clients
SELECT COUNT(*) FROM clients_client;
-- Expected: 12

# Check documents
SELECT COUNT(*) FROM documents_document;
-- Expected: 8+

# Check dependencies
SELECT COUNT(*) FROM dependencies_dependency;
-- Expected: 30+

# Check reminders
SELECT COUNT(*) FROM dependencies_reminder;
-- Expected: 30+

# Check reports
SELECT COUNT(*) FROM reports_reportdraft;
-- Expected: 2
```

## Common Test Failures and Fixes

### RLS Fixture Issues

**Error**: `RuntimeError: Database access not allowed`

**Fix**: Use `@pytest.mark.django_db(transaction=True)` for tests that modify RLS settings

### Import Errors

**Error**: `ModuleNotFoundError: No module named 'agents.learning.record'`

**Fix**: LearningEvent is defined in `__init__.py`, import from `agents.learning` directly

### Timezone Issues

**Error**: `AttributeError: module 'django.utils.timezone' has no attribute 'utc'`

**Fix**: Use `datetime.timezone.utc` instead of `timezone.utc`

### Encryption Issues

**Error**: Decryption fails with "AAD binding failed"

**Fix**: Ensure you're using the correct client ID when decrypting

## Coverage Reports

Generate coverage report:

```bash
pytest --cov=. --cov-report=html
open htmlcov/index.html
```

Target coverage: 80%+ for critical paths (encryption, redaction, RLS).

## Continuous Testing

Run tests in watch mode during development:

```bash
pytest-watch tests/
```

Or use pytest-xdist for parallel execution:

```bash
pytest -n auto tests/
```
