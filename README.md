# CPA Assistant

A working prototype that automates the compliance burden in small-to-mid CPA firms, freeing accountants to spend more time on high-margin advisory work.

> **The core problem:** CPA firms spend enormous time chasing clients for documents, managing dependencies, and re-learning client context every busy season — work that does not bill at advisory rates. This system replaces that overhead with deterministic automation and firm-specific AI intelligence, with a human accountant always in the loop before any action is taken.

---

## What It Does

Three automation pillars, each solving a distinct pain point identified in research with CPA firm leadership:

### 1. Workflow & Client Management
The compliance-vs-advisory bottleneck — accountants lose hours/week routing tasks, chasing documents, and tracking filing status across dozens of clients.

**Executive perspective**
- Bird's-eye firm dashboard: fee at risk, document chasing cost, employee utilization, burnout tracker
- Margin guard: computes chasing hours × loaded labor rate per client, surfaces which relationships are bleeding time
- Exec analytics: staff performance, client count distribution, YTD chasing hours

**Staff (employee) perspective**
- Active Kanban board across all assigned clients: Awaiting Docs → Partial → In Prep → Ready to File → Overdue Risk
- Per-client action items: what to ask for, what to do next
- Staff picker with utilization and chasing hours visible at selection time

**Dependency tracker** (both perspectives)
- PBC (Prepared by Client) registry per client per tax year
- One-click email reminders with idempotency (no duplicate sends)
- APScheduler-based cron reminders with configurable frequency
- Future dependency predictions based on client entity type and prior filings

**Estimated value (35-person firm, 30 operational users):**
30 × 6.7 hrs/week × 48 weeks = **9,648 hours/year saved** → **$526,279/year** labor value
*(Source: Karbon 2024 firm usage survey)*

---

### 2. Ghost Knowledge Base — Client History Intelligence
The talent crisis problem: when an accountant leaves or transitions clients, firm-specific knowledge walks out the door.

- **Client Intelligence**: unified LLM call combining ghost wiki (tribal knowledge) + flight risk analysis per client
- Surfaces: client behavior history, document responsiveness patterns, recent firm changes (staff transitions), preferences, recommended actions
- Cached per client in `backend/store/client_insights.json`; refreshable on demand
- Pre-meeting briefer: auto-generates meeting context before a client call
- Flight risk scoring: identifies clients at risk of churning

**Estimated value (24 client-serving users):**
24 × 3.1 hrs/week × 48 weeks = **3,571 hours/year saved** → **$194,802/year** labor value
*(Source: Karbon 2024 — document access + email/conversation summarization)*

---

### 3. Legislative & Compliance Radar
Regulatory complexity and tax law changes create ongoing research overhead, especially for multi-state clients.

- Tracks federal and state-level legislative/regulatory changes
- Matches changes to affected clients based on entity type, state, and financial profile
- Surfaces potential advisory margin: which clients present upsell opportunities given new rules
- 6-hour cache TTL with manual refresh; LLM enrichment for dense legal text summarization

**Estimated value (5 tax professionals):**
5 × 5 hrs/week × 48 weeks = **1,200 hours/year saved** → **$65,458/year** labor value
*(Source: Thomson Reuters July 2024 — AI freeing 5 hrs/week for tax professionals)*

---

### What Is Deliberately Not Built
A fully autonomous tax advisory agent — AI giving client-specific advice independently — is explicitly out of scope. Tax advice requires professional judgment under liability: interpreting ambiguous regulations, weighing client-specific risk tolerance, and owning decisions that are defensible under audit. AI cannot be held accountable for mistakes in a domain where one wrong recommendation can trigger penalties, audits, or legal exposure. The human CPA stays in the loop on all advisory outputs.

---

## Stack

| Layer | Technology |
|---|---|
| Backend API | FastAPI (Python), port 8000 |
| Frontend | Next.js 15 (App Router) + Tailwind CSS |
| LLM | Anthropic Claude (deterministic math first, LLM for narrative synthesis only) |
| OCR | PyMuPDF + Tesseract (W-2 extraction, no LLM) |
| Persistence | Flat JSON cache in `backend/store/` |
| Source data | Synthetic mock fixtures in `mock_data/cpa_demo_data/` |
| Scheduling | APScheduler (in-process, cron + one-time reminders) |
| Email | Configurable SMTP |

**Design principle:** All financial values (margin, chasing cost, utilization, tax calculations) are computed in deterministic Python. The LLM is only called for narrative synthesis and classification *after* numbers are assembled. A wrong number is worse than an empty field.

---

## Quick Start

### Prerequisites

- Python 3.11+
- Node.js 18+
- Tesseract OCR (`brew install tesseract` on macOS)
- Anthropic API key (for client intelligence and legislative enrichment features)

### Backend

```bash
cd backend
pip install -r requirements.txt
cp ../.env.example ../.env
# Add your ANTHROPIC_API_KEY to .env
uvicorn main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

App runs at `http://localhost:3000`. Backend API at `http://localhost:8000`.

### Environment Variables

```
ANTHROPIC_API_KEY=sk-ant-...
```

All other configuration uses defaults from `mock_data/cpa_demo_data/firm_config.json`.

---

## Running Tests

```bash
cd backend

# Dependency / PBC tracker
python test_pbc.py

# Ghost knowledge base
python test_ghost.py

# Flight risk scoring
python test_flight_risk.py

# Advisory filter
python test_advisory.py

# Tax calculator
python test_tax.py

# Anomaly detection
python test_anomaly.py

# Dispatcher engine
python test_dispatcher.py

# BOI compliance radar
python test_boi.py

# Shoebox pipeline (document ingestion)
python test_shoebox.py
```

---

## Project Structure

```
CPA_Assistant/
├── backend/
│   ├── main.py                    # FastAPI app — all API endpoints
│   ├── agents/                    # LLM-backed agents (narrative synthesis only)
│   │   ├── client_intelligence_agent.py   # Ghost wiki + flight risk unified
│   │   ├── ghost_agent.py                 # Tribal knowledge base
│   │   ├── flight_risk_agent.py           # Client churn scoring
│   │   ├── legislative_radar_agent.py     # Legislative change detection
│   │   ├── legislative_enrichment_agent.py
│   │   ├── pre_briefer_agent.py           # Meeting prep briefer
│   │   ├── report_agent.py                # Client report generation
│   │   ├── advisory_agent.py              # Advisory opportunity detection
│   │   ├── penalty_radar_agent.py         # Penalty risk detection
│   │   ├── future_dependency_agent.py     # PBC prediction
│   │   ├── pbc_agent.py
│   │   ├── shoebox_agent.py
│   │   └── tax_scenario_agent.py
│   ├── pipeline/                  # Deterministic computation (no LLM)
│   │   ├── margin_engine.py               # Doc-chasing P&L, fee at risk
│   │   ├── dependency_engine.py           # PBC registry and bootstrap
│   │   ├── reminder_engine.py             # APScheduler cron/one-time reminders
│   │   ├── email_engine.py                # SMTP email with audit log
│   │   ├── metrics_engine.py              # Staff utilization, burnout
│   │   ├── legislative_matcher.py         # Client ↔ legislative change matching
│   │   ├── legislative_scraper.py         # IRS/state feed scraping
│   │   ├── tax_calculator.py              # Deterministic tax math
│   │   ├── anomaly_engine.py              # Confidence/range/cross-field checks
│   │   ├── advisory_filter.py
│   │   ├── dispatcher_engine.py
│   │   ├── pbc_comm_engine.py
│   │   ├── report_store.py                # Report approve/reject lifecycle
│   │   ├── shoebox_pipeline.py            # Document ingestion
│   │   ├── boi_rules.py                   # BOI compliance rules
│   │   └── w2_ocr_parser.py               # PyMuPDF + Tesseract W-2 OCR
│   ├── store/                     # JSON cache layer (runtime-written)
│   │   ├── client_insights.json           # Cached client intelligence per client
│   │   ├── margin_cache.json              # Firm-wide margin report cache
│   │   ├── dependency_registry.json       # PBC registry (source of truth)
│   │   ├── reminders.json                 # Persisted reminder schedules
│   │   ├── legislative_cache.json         # 6-hour legislative cache
│   │   ├── reports_registry.json          # Generated client reports
│   │   ├── bootstrap_log.json
│   │   └── cron_schedules.json
│   └── scripts/
│       ├── bulk_bootstrap.py              # Bootstrap all 150 clients
│       └── generate_staff_roster.py
├── frontend/
│   ├── app/
│   │   └── page.tsx                       # Single-page SPA (~3000 lines)
│   └── lib/
│       └── api.ts                         # Typed API client (fde.* methods)
├── mock_data/
│   └── cpa_demo_data/             # Synthetic source data (read-only)
│       ├── clients.json                   # 150 client records
│       ├── staff.json                     # Staff roster
│       ├── work_log.json                  # All time entries (2.9MB)
│       ├── emails.json                    # Client email history
│       ├── documents/                     # Per-client document metadata
│       ├── required_documents.json        # PBC requirement definitions
│       ├── firm_config.json               # Firm-level configuration
│       └── W2_Sample.pdf                  # Sample W-2 for OCR testing
├── agents/                        # Shared legacy agent modules
├── docs/
│   ├── logs/                      # Session logs
│   └── memory/                    # Persistent context, decisions, todo
└── tests/                         # Integration test scripts
```

---

## Key API Endpoints

### Executive / Firm-wide
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/executive/doc-chasing-margin` | Firm-wide chasing P&L, fee at risk |
| `GET` | `/api/executive/staff-roster` | All staff with utilization and chasing hours |
| `GET` | `/api/executive/kanban` | Firm-wide client kanban by filing status |

### Client Intelligence
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/client-intelligence/{client_id}` | Ghost wiki + flight risk |
| `GET` | `/api/client-intelligence/list` | Client intelligence summaries |
| `GET` | `/api/pre-briefer/{client_id}` | Meeting prep brief |

### Dependency Tracking (PBC)
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/dependencies/{client_id}` | PBC registry for a client |
| `POST` | `/api/dependencies/bootstrap/{client_id}` | Seed PBC list from required docs |
| `POST` | `/api/dependencies/{dep_id}/send-email` | Send one-time reminder |
| `POST` | `/api/reminders/` | Create cron reminder schedule |

### Legislative Radar
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/legislative-radar` | All recent changes with client impact |
| `GET` | `/api/legislative-radar/{client_id}` | Changes affecting a specific client |

### W-2 OCR
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/ocr/w2` | Upload PDF → extracted fields + confidence scores + bounding boxes |

### Reports & Action Items
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/action-items/{client_id}` | Generated action items for a client |
| `POST` | `/api/action-items/{client_id}/generate` | Refresh action items |
| `GET` | `/api/reports/{client_id}` | Client report history |

---

## Design Decisions

- **No database** — all persistence uses flat JSON in `backend/store/`. Zero setup for a prototype; migrating to SQLite or Postgres is a deliberate future step.
- **No LLM for numbers** — margin, utilization, chasing cost, tax math are all deterministic Python. LLM is only the presentation layer.
- **No autonomous advisory** — every AI output goes through an accountant before any action. Human-in-the-loop is non-negotiable given IRS liability exposure.
- **Mock data only** — `mock_data/cpa_demo_data/` contains 150 synthetic clients, 20 staff, and 2.9MB of work log entries. No real client PII is ever committed.

---

## License

Proprietary — All rights reserved.
