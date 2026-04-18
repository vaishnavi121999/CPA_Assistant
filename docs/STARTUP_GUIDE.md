# CPA Assistant - Startup Guide

This guide explains how to start the CPA Assistant application and test all features.

## Prerequisites

- Docker and Docker Compose
- Python 3.13+
- Node.js 18+
- Postmark server token (for email sending)

## Environment Setup

1. **Clone the repository** (if not already done)

2. **Create environment files**:

   ```bash
   # Backend environment
   cp backend/.env.example backend/.env
   # Edit backend/.env with your values:
   # - POSTMARK_SERVER_TOKEN=your_postmark_token
   # - ANTHROPIC_API_KEY=your_anthropic_api_key
   # - MINIO_ACCESS_KEY=minioadmin
   # - MINIO_SECRET_KEY=minioadmin
   ```

3. **Start infrastructure services** (Postgres, Redis, MinIO, Mailhog):

   ```bash
   docker-compose up -d
   ```

4. **Install Python dependencies**:

   ```bash
   cd backend
   pip install -r requirements.txt
   ```

5. **Install Node.js dependencies**:

   ```bash
   cd frontend
   npm install
   ```

6. **Run database migrations**:

   ```bash
   cd backend
   python manage.py migrate
   ```

7. **Seed realistic CPA data**:

   ```bash
   python scripts/seed_data.py
   ```

   This creates:
   - 2 CPA firms
   - 6 users (partner, senior accountant, staff accountant per firm)
   - 12 clients with realistic tax situations
   - Documents (W-2s, 1099-INTs) with extracted fields
   - Dependencies based on client tax situations
   - Reminder schedules
   - Time entries
   - Draft reports
   - Skills documentation

## Starting the Application

### Backend (Django API)

```bash
cd backend
python manage.py runserver
```

The API will be available at `http://localhost:8000`

### Frontend (Next.js)

```bash
cd frontend
npm run dev
```

The frontend will be available at `http://localhost:3000`

### Celery Worker (for async tasks)

```bash
cd backend
celery -A config worker -l info
```

### Celery Beat (for scheduled reminders)

```bash
cd backend
celery -A config beat -l info
```

## Initial User Setup

The seed script creates users with these credentials (replace with your own in production):

**Firm 1: Johnson & Smith CPAs**
- Partner: partner_johnson@johnsonsmithcpas.com
- Senior: senior_johnson@johnsonsmithcpas.com
- Staff: staff_johnson@johnsonsmithcpas.com

**Firm 2: Williams Tax & Accounting**
- Partner: partner_williams@williamstax.com
- Senior: senior_williams@williamstax.com
- Staff: staff_williams@williamstax.com

All users have a default password. You'll need to set TOTP during first login.

## Testing All Features

### M1: Data-entry Automation

1. **Document Upload**:
   - Navigate to `/intake` in the frontend
   - Select a client from the seeded data (e.g., "john_smith")
   - Upload a W-2 PDF
   - Verify extraction results

2. **Anomaly Detection**:
   - Upload a document with low confidence fields
   - Verify flags are raised
   - Test range anomaly by uploading with invalid values

3. **Review UI**:
   - Navigate to `/intake/[document_id]`
   - Review extracted fields
   - Accept, edit, or reject fields
   - Verify audit log entries

### M2: Dependency Tracking

1. **Dependencies List**:
   - Navigate to `/dependencies`
   - View seeded dependencies for each client
   - Verify status (pending, received, etc.)

2. **Send Reminder Email**:
   - Click "Send Email" on a dependency
   - Verify email is sent (check Mailhog at http://localhost:8025)
   - Verify idempotency key is logged

3. **Reminder Scheduling**:
   - Navigate to `/dependencies` and view reminder schedules
   - Verify DST handling by testing timezone transitions
   - Verify weekend/holiday skip rules

4. **Time Entry Tracking**:
   - Start tracking time on a dependency
   - Stop tracking after completing work
   - Verify time entry is recorded in dashboard

5. **Future Dependency Prediction**:
   - Navigate to a client profile
   - View suggested future dependencies
   - Approve or reject suggestions

### M3: Manual Client Reporting

1. **Create Draft Report**:
   - Navigate to `/reports`
   - Click "New Report"
   - Select client and template (e.g., "tax_summary")
   - Generate report with context data

2. **Finalize Report**:
   - Review draft content
   - Click "Finalize" to create immutable version
   - Verify version is created with hash

3. **Amend Report**:
   - On a finalized report, click "Amend"
   - Edit content
   - Verify amendment chain is preserved

4. **Skills Documentation**:
   - Navigate to skills docs section
   - View proposed skills updates
   - Approve or reject proposals
   - Verify PII safety checks

## API Endpoints

### Authentication
- `POST /api/auth/login` - Login with email/password
- `POST /api/auth/totp/verify` - Verify TOTP code
- `POST /api/auth/logout` - Logout

### Documents (M1)
- `GET /api/documents` - List documents
- `POST /api/documents/upload` - Upload document
- `GET /api/documents/{id}` - Get document details
- `GET /api/documents/{id}/extracted-fields` - Get extracted fields
- `GET /api/documents/{id}/flags` - Get flags

### Dependencies (M2)
- `GET /api/dependencies` - List dependencies
- `POST /api/dependencies` - Create dependency
- `POST /api/dependencies/{id}/send-email` - Send reminder email
- `GET /api/reminders` - List reminders
- `GET /api/time-entries` - List time entries
- `POST /api/time-entries` - Create time entry

### Reports (M3)
- `GET /api/report-drafts` - List draft reports
- `POST /api/report-drafts` - Create draft report
- `POST /api/report-drafts/{id}/finalize` - Finalize draft
- `POST /api/report-drafts/{id}/amend` - Amend finalized report
- `GET /api/report-versions` - List report versions
- `GET /api/skills-docs` - List skills docs
- `POST /api/skills-docs/{id}/approve` - Approve skills doc

## Troubleshooting

### Database Connection Issues
```bash
# Check if Postgres is running
docker-compose ps postgres

# Restart Postgres
docker-compose restart postgres
```

### Redis Connection Issues
```bash
# Check if Redis is running
docker-compose ps redis

# Restart Redis
docker-compose restart redis
```

### Celery Not Processing Tasks
```bash
# Check Celery worker logs
# Ensure worker is running with correct broker URL
```

### Frontend Build Errors
```bash
cd frontend
rm -rf .next node_modules
npm install
npm run dev
```

## Security Notes

- All PII is encrypted at rest using AES-256
- Email addresses are encrypted in the database
- Row-Level Security (RLS) enforces tenant isolation
- All API endpoints require authentication
- TOTP MFA is required for all users
