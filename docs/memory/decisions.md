# Decisions

2026-04-18 - Backend scope for this sprint
Chose to focus on dependency tracking, email/reminder engine, margin P&L, future dependency agent, and reports. Held document ingestion + low-confidence flagging for a later sprint. Excluded client history cleanup, scope creep detection, staff burnout predictor, and behavior tracking → skills.md entirely.

2026-04-18 - Deterministic math, LLM presentation layer
Chose to compute all financial values (margin_engine, penalty_radar, tax_calculator) in Python code, never by LLM. LLM is only used for narrative synthesis and classification after numbers are assembled. Reason: accuracy over helpfulness — a wrong number is worse than an empty field.

2026-04-18 - APScheduler in-process for cron reminders
Chose APScheduler (BackgroundScheduler) over a separate celery/redis setup to keep the stack minimal. Cron schedules persisted to JSON and restored on startup.

2026-04-18 - PII-safe audit log
Email audit log stores only recipient_domain (not full address), opaque IDs, and outcome. Never logs subject, body, or client names. Reason: IRS Publication 4557 / FTC Safeguards Rule compliance.

2026-04-18 - Frontend: Meridian Terminal design system
Chose dark financial-terminal aesthetic (Syne + IBM Plex Mono + Instrument Sans, amber/emerald/blue accents on near-black surfaces) over a light or generic SaaS look. Single page.tsx SPA pattern with view-switching state to avoid Next.js routing complexity at this stage.

2026-04-18 - Backend base URL in lib/api.ts
fde.* methods call http://localhost:8000 directly; all routes already include the /api/ prefix.
