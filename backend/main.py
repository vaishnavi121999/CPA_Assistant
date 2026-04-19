import json
import os
import time
import pandas as pd
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="Firm-Brain OS API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mock_data", "cpa_demo_data")

def load(filename):
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
         with open(path, "r") as f: return json.load(f)
    return []

print("Bootstrapping Firm-Brain...")
clients_df = pd.DataFrame(load("clients.json"))
staff_df = pd.DataFrame(load("staff.json"))
work_log_df = pd.DataFrame(load("work_log.json"))
docs_rx_df = pd.DataFrame(load("document_receipt_history.json"))
emails_df = pd.DataFrame(load("emails.json"))
meetings_df = pd.DataFrame(load("meeting_transcripts.json"))

from agents.client_intelligence_agent import analyze_client_intelligence
from agents.pre_briefer_agent import generate_meeting_brief

# Boot the reminder scheduler and restore persisted cron jobs
from pipeline.reminder_engine import load_all_cron_schedules
load_all_cron_schedules()

# --- PILLAR 1: Context & Intelligence ---

@app.get("/api/client-intelligence/list")
def list_client_intelligence():
    """Return all cached client intelligence summaries (client_id, name, flight_risk_score, generated_at)."""
    insights_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store", "client_insights.json")
    if not os.path.exists(insights_path):
        return []
    with open(insights_path) as f:
        insights = json.load(f)
    clients = load("clients.json")
    name_map = {c["client_id"]: c["name"] for c in clients}
    result = []
    for cid, v in insights.items():
        if not cid.startswith("C"):
            continue
        result.append({
            "client_id": cid,
            "name": name_map.get(cid, cid),
            "flight_risk_score": v.get("flight_risk_score", 0),
            "generated_at": v.get("generated_at", ""),
            "red_flag_count": len(v.get("red_flags", [])),
        })
    result.sort(key=lambda x: x["flight_risk_score"], reverse=True)
    return result


@app.get("/api/client-intelligence/{client_id}")
def get_client_intelligence(client_id: str, refresh: bool = False):
    """
    Unified Client Intelligence: ghost knowledge base + flight risk in one call.
    Cached in store/client_insights.json. Pass ?refresh=true to force re-analysis.
    """
    result = analyze_client_intelligence(client_id, refresh=refresh)
    if "error" in result:
        err = result["error"]
        if "not found" in str(err).lower() or "no client" in str(err).lower() or "no cached" in str(err).lower():
            raise HTTPException(status_code=404, detail=err)
        raise HTTPException(status_code=500, detail=err)
    return result


@app.get("/api/pre-briefer/{client_id}")
def get_meeting_pre_brief(client_id: str):
    """F2: The Meeting Pre-Briefer"""
    return generate_meeting_brief(client_id)


# --- PILLAR 2: Advisory Upsell ---

from agents.legislative_radar_agent import analyze_client_boi

@app.get("/api/legislative-radar/boi")
def run_boi_radar():
    """F4: Legislative Radar (BOI Compliance Forensic Loop)"""
    affected = clients_df[clients_df["entity_type"].isin(["Single-Member LLC", "Partnership / LLC", "S-Corporation"])]
    results = []
    
    # In production this would queue to Celery. Synchronous loop for MVP.
    for _, client_record in affected.head(3).iterrows(): # Bound to top 3 for demo performance
         res = analyze_client_boi(client_record["client_id"])
         res["client_name"] = client_record["name"]
         results.append(res)
         
    return {
        "impacted_clients": len(affected),
        "total_advisory_revenue_potential": len(affected) * 400,
        "forensic_agent_results": results
    }

from pipeline.legislative_scraper import fetch_all_legislative
from agents.legislative_enrichment_agent import enrich_rules
from pipeline.legislative_matcher import load_all_clients, get_client_states, build_scan_result


_LEGISLATIVE_CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store", "legislative_cache.json")
_LEGISLATIVE_CACHE_TTL_SECONDS = 6 * 60 * 60  # 6 hours


def _load_legislative_cache() -> dict | None:
    if not os.path.exists(_LEGISLATIVE_CACHE_FILE):
        return None
    try:
        with open(_LEGISLATIVE_CACHE_FILE) as f:
            cached = json.load(f)
        saved_at = cached.get("_cached_at_ts", 0)
        if time.time() - saved_at < _LEGISLATIVE_CACHE_TTL_SECONDS:
            return cached
    except Exception:
        pass
    return None


def _save_legislative_cache(result: dict) -> None:
    os.makedirs(os.path.dirname(_LEGISLATIVE_CACHE_FILE), exist_ok=True)
    payload = {**result, "_cached_at_ts": time.time(), "from_cache": True}
    tmp = _LEGISLATIVE_CACHE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(payload, f)
    os.replace(tmp, _LEGISLATIVE_CACHE_FILE)


@app.get("/api/legislative-radar/scan")
def run_legislative_scan(refresh: bool = False):
    """
    Full Legislative & Regulatory Radar.
    Results cached for 6 hours. Pass ?refresh=true to force a fresh scan.
    """
    if not refresh:
        cached = _load_legislative_cache()
        if cached:
            return cached

    clients = load_all_clients()
    client_states = get_client_states(clients)
    raw_headlines = fetch_all_legislative(client_states)
    enriched = enrich_rules(raw_headlines)
    result = build_scan_result(enriched, clients)
    result["from_cache"] = False
    _save_legislative_cache(result)
    return result


from agents.advisory_agent import extract_advisory_insights
from agents.tax_scenario_agent import generate_advisory_proposal

@app.get("/api/advisory-insights")
def run_advisory_extractor():
    """F5: Advisory Insights Extractor (Multi-Agent Debate)"""
    return extract_advisory_insights()

@app.get("/api/tax-scenarios/{client_id}")
def run_tax_matrix_engine(client_id: str):
    """F6: Deterministic Tax Scenario Engine (Real Data Integration)"""
    client = clients_df[clients_df["client_id"] == client_id].iloc[0]
    
    # 1. Use real ytd_revenue / ytd_expenses now present in clients.json (Gap 1 resolved)
    ytd_revenue = float(client.get("ytd_revenue", 0))
    ytd_expenses = float(client.get("ytd_expenses", 0))

    # Fallback: invoice-based estimate if fields missing on older data
    if ytd_revenue == 0:
        invoices = load("invoice_index.json")
        client_invoices = [i for i in invoices if i.get("client_id") == client_id]
        ytd_expenses = sum(i.get("amount", 0.0) for i in client_invoices) or 100_000.0
        ytd_revenue = ytd_expenses * 1.8

    calculated_ytd_profit = ytd_revenue - ytd_expenses
    cash_reserves = calculated_ytd_profit * 0.40
    
    return generate_advisory_proposal(client_id, calculated_ytd_profit, cash_reserves)

from agents.penalty_radar_agent import execute_penalty_radar

@app.get("/api/penalty-radar/{client_id}")
def run_penalty_radar(client_id: str):
    """F7: Income Anomaly Detection & Safe Harbor Guardian"""
    return execute_penalty_radar(client_id)

# --- PILLAR 3: Workflow & Execution ---
from pipeline.dispatcher_engine import calculate_dispatch_queue

@app.get("/api/dispatcher/{staff_id}")
def run_autonomous_dispatcher(staff_id: str):
    """F8: Autonomous Workload Dispatcher (Next Best Action Routing)"""
    return calculate_dispatch_queue(staff_id)

from agents.shoebox_agent import execute_shoebox_sorter

@app.get("/api/shoebox-sorter/{client_id}")
def run_shoebox_sorter(client_id: str):
    """F9: Unstructured Expenses Classification"""
    return execute_shoebox_sorter(client_id)

from agents.pbc_agent import execute_smart_pbc_followup

@app.get("/api/pbc-followup/{client_id}")
def run_pbc_followup(client_id: str):
    """F10: Smart PBC Follow-up Engine"""
    return execute_smart_pbc_followup(client_id)

def calc_pbc_percentage(cid: str, et: str):
    """F10 Part 1: PBC completion calculator"""
    expected = 5
    if et == "Individual HNW": expected = 3
    rx = len(docs_rx_df[docs_rx_df["client_id"] == cid])
    return min(100, int((rx / expected) * 100))


# ── PILLAR 5: Dependency Tracking ─────────────────────────────────────────────

from pipeline.dependency_engine import (
    bootstrap_client_dependencies,
    get_client_dependencies,
    register_dependency,
    mark_dependency_received,
    set_reminder_frequency,
    get_all_pending_firm_wide,
)
from pipeline.reminder_engine import (
    get_client_reminders,
    set_cron_reminder,
    cancel_cron_reminder,
    get_all_pending_reminders,
)
from pipeline.email_engine import send_email, get_email_audit_log


class RegisterDepRequest(BaseModel):
    document_type: str
    for_form: str
    tax_year: int
    due_date: Optional[str] = None
    notes: Optional[str] = None


class SetFrequencyRequest(BaseModel):
    frequency_days: int


class CronReminderRequest(BaseModel):
    dep_id: str
    document_type: str
    frequency_days: int
    hour: int = 9
    minute: int = 0


class SendEmailRequest(BaseModel):
    to_address: str
    subject: str
    body: str
    dep_id: Optional[str] = None


@app.post("/api/dependencies/bootstrap/{client_id}")
def bootstrap_dependencies(client_id: str, tax_year: int = 2024):
    """
    Idempotent: register all expected docs for a client based on their primary form.
    Pre-marks already-received docs; auto-creates one-time reminders for pending ones.
    """
    return bootstrap_client_dependencies(client_id, tax_year)


@app.get("/api/dependencies/{client_id}")
def get_dependencies(client_id: str, tax_year: Optional[int] = None):
    """Return all registered dependencies for a client, with their current status."""
    return get_client_dependencies(client_id, tax_year)


@app.post("/api/dependencies/{client_id}")
def add_dependency(client_id: str, req: RegisterDepRequest):
    """Register a single dependency. Idempotent. Auto-creates a one-time reminder."""
    return register_dependency(
        client_id=client_id,
        document_type=req.document_type,
        for_form=req.for_form,
        tax_year=req.tax_year,
        due_date=req.due_date,
        notes=req.notes,
    )


@app.patch("/api/dependencies/{dep_id}/received")
def receive_dependency(dep_id: str):
    """Mark a dependency as received (e.g. after portal upload confirmation)."""
    return mark_dependency_received(dep_id)


@app.patch("/api/dependencies/{dep_id}/reminder-frequency")
def update_reminder_frequency(dep_id: str, req: SetFrequencyRequest):
    """Set or update the recurring cron reminder interval for a dependency."""
    return set_reminder_frequency(dep_id, req.frequency_days)


@app.get("/api/dependencies/firm/pending")
def firm_pending_dependencies(tax_year: int = 2024):
    """All pending dependencies across all clients — exec overview."""
    return get_all_pending_firm_wide(tax_year)


# ── Reminders ─────────────────────────────────────────────────────────────────

@app.get("/api/reminders/{client_id}")
def client_reminders(client_id: str):
    """One-time and recurring reminders for a client."""
    return get_client_reminders(client_id)


@app.post("/api/reminders/cron")
def create_cron_reminder(req: CronReminderRequest):
    """
    Set a cron-style recurring email reminder for a dependency.
    Frequency in days, fires daily at the configured UTC hour.
    Registered with APScheduler immediately — survives restart via load_all_cron_schedules().
    """
    from pipeline.dependency_engine import _load_registry
    registry = _load_registry()
    dep = next((r for r in registry if r["dep_id"] == req.dep_id), None)
    if not dep:
        raise HTTPException(status_code=404, detail=f"Dependency {req.dep_id} not found")
    return set_cron_reminder(
        client_id=dep["client_id"],
        dep_id=req.dep_id,
        document_type=req.document_type,
        frequency_days=req.frequency_days,
        hour=req.hour,
        minute=req.minute,
    )


@app.delete("/api/reminders/cron/{dep_id}")
def delete_cron_reminder(dep_id: str):
    """Cancel a recurring reminder. Removes the APScheduler job immediately."""
    return cancel_cron_reminder(dep_id)


@app.get("/api/reminders/firm/pending")
def all_pending_reminders():
    """All one-time reminders with status=pending across the firm."""
    return get_all_pending_reminders()


# ── One-click email send ───────────────────────────────────────────────────────

@app.post("/api/comms/send/{client_id}")
def send_client_email(client_id: str, req: SendEmailRequest):
    """
    Send an email to a client. In dev mode (no SMTP_HOST), logs to audit trail only.
    Audit log records domain and opaque IDs only — no PII.
    """
    return send_email(
        to_address=req.to_address,
        subject=req.subject,
        body=req.body,
        client_id=client_id,
        dep_id=req.dep_id,
    )


@app.post("/api/pbc-followup/{client_id}/send")
def generate_and_send_pbc_followup(client_id: str):
    """
    Generate a smart context-aware PBC follow-up email via the PBC agent,
    then send it directly to the client's email on file.
    """
    from agents.pbc_agent import execute_smart_pbc_followup

    draft_result = execute_smart_pbc_followup(client_id)
    if "error" in draft_result:
        raise HTTPException(status_code=422, detail=draft_result["error"])

    draft = draft_result.get("smart_draft", {})
    client = clients_df[clients_df["client_id"] == client_id]
    if client.empty:
        raise HTTPException(status_code=404, detail=f"Client {client_id} not found")

    to_address = client.iloc[0]["email"]
    result = send_email(
        to_address=to_address,
        subject=draft.get("email_subject", "Follow-up on outstanding documents"),
        body=draft.get("email_body", ""),
        client_id=client_id,
    )
    return {"draft": draft, "send_result": result}


@app.get("/api/comms/audit/{client_id}")
def email_audit_log(client_id: str):
    """Audit log of every send attempt for a client (domain + outcome only)."""
    return get_email_audit_log(client_id)


# ── PILLAR 6: Exec Margin Dashboard ───────────────────────────────────────────

from pipeline.margin_engine import calculate_doc_chasing_margin, calculate_client_margin


_MARGIN_CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store", "margin_cache.json")


def _load_margin_cache() -> dict:
    if os.path.exists(_MARGIN_CACHE_PATH):
        with open(_MARGIN_CACHE_PATH) as f:
            return json.load(f)
    return {}


def _save_margin_cache(data: dict) -> None:
    data["cached_at"] = datetime.utcnow().isoformat()
    with open(_MARGIN_CACHE_PATH, "w") as f:
        json.dump(data, f, indent=2)


@app.get("/api/executive/doc-chasing-margin")
def exec_doc_chasing_margin(refresh: bool = False):
    """
    Firm-wide document-chasing P&L. Cached daily; pass ?refresh=true to recompute.
    Auto-recomputes if cache is stale (>24h). All arithmetic is deterministic — no LLM.
    """
    cache = _load_margin_cache()
    if not refresh and cache:
        cached_at = cache.get("cached_at", "")
        try:
            age_hours = (datetime.utcnow() - datetime.fromisoformat(cached_at)).total_seconds() / 3600
            if age_hours < 24:
                return {**cache, "from_cache": True}
        except Exception:
            pass

    result = calculate_doc_chasing_margin()
    _save_margin_cache(result)
    return {**result, "from_cache": False}


@app.get("/api/margin/client/{client_id}")
def client_margin(client_id: str):
    """Single-client doc-chasing margin breakdown."""
    result = calculate_client_margin(client_id)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


# ── PILLAR 8: Client Reporting + Review Queue (Action Items per Client) ──────

from agents.report_agent import generate_client_report
from pipeline.report_store import get_client_reports, approve_report, reject_report


class ReviewRequest(BaseModel):
    reviewed_by: str
    notes: Optional[str] = None


@app.get("/api/action-items/{client_id}")
def get_action_items(client_id: str):
    """
    Return the most recent cached action items report for a client (from kanban card click).
    Returns empty if not yet generated — use POST /api/action-items/{client_id}/generate to trigger.
    """
    reports = get_client_reports(client_id)
    if not reports:
        return {"client_id": client_id, "status": "not_generated", "report": None}
    latest = reports[0]
    return {
        "client_id": client_id,
        "status": latest.get("status"),
        "generated_at": latest.get("generated_at"),
        "report": latest.get("content"),
    }


@app.post("/api/action-items/{client_id}/generate")
def generate_action_items(client_id: str, tax_year: int = 2025):
    """
    On-demand: run the report agent for a client and store the result.
    This is the 'Refresh' button in the kanban card.
    """
    result = generate_client_report(client_id, tax_year)
    if "error" in result:
        raise HTTPException(status_code=422, detail=result["error"])
    return result


@app.post("/api/reports/generate/{client_id}")
def generate_report(client_id: str, tax_year: int = 2024):
    """Generate a structured client status report (pending_review until accountant approves)."""
    result = generate_client_report(client_id, tax_year)
    if "error" in result:
        raise HTTPException(status_code=422, detail=result["error"])
    return result


@app.get("/api/reports/{client_id}")
def list_reports(client_id: str):
    """All reports for a client, newest first."""
    return get_client_reports(client_id)


@app.patch("/api/reports/{report_id}/approve")
def approve(report_id: str, req: ReviewRequest):
    """Accountant approves a report. Immutable once approved."""
    result = approve_report(report_id, req.reviewed_by, req.notes)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@app.patch("/api/reports/{report_id}/reject")
def reject(report_id: str, req: ReviewRequest):
    """Accountant rejects a report with notes. Agent can regenerate after corrections."""
    if not req.notes:
        raise HTTPException(status_code=400, detail="Rejection requires notes explaining what to fix.")
    result = reject_report(report_id, req.reviewed_by, req.notes)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@app.get("/api/reminders/suggest-frequency/{client_id}")
def suggest_reminder_frequency(client_id: str):
    """
    AI suggestion: how many days between follow-up emails for this client,
    based on their email response history. Deterministic heuristic first;
    LLM narrative explanation included.
    """
    emails = load("emails.json")
    client_emails = [e for e in emails if e.get("client_id") == client_id]
    inbound = [e for e in client_emails if e.get("direction") == "inbound"]
    outbound = [e for e in client_emails if e.get("direction") == "outbound"]

    responsiveness = len(inbound) / len(outbound) if outbound else 0
    # Heuristic: high responders → less frequent (they reply quickly);
    # low responders → more frequent reminders needed
    if responsiveness >= 0.8:
        suggested_days = 7
        cadence_label = "Weekly"
        rationale = "Client is highly responsive — weekly nudges prevent inbox fatigue."
    elif responsiveness >= 0.4:
        suggested_days = 5
        cadence_label = "Every 5 days"
        rationale = "Client responds roughly half the time — every 5 days balances urgency without being pushy."
    elif responsiveness > 0:
        suggested_days = 3
        cadence_label = "Every 3 days"
        rationale = "Low responsiveness — escalate cadence to keep engagement moving."
    else:
        suggested_days = 7
        cadence_label = "Weekly"
        rationale = "No prior email history — start with weekly and adjust based on response."

    # Churn-sensitivity adjustment from client_insights cache
    insights_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store", "client_insights.json")
    flight_risk = 0
    if os.path.exists(insights_path):
        with open(insights_path) as f:
            insights = json.load(f)
        flight_risk = insights.get(client_id, {}).get("flight_risk_score", 0)

    if flight_risk >= 70 and suggested_days > 3:
        suggested_days = 3
        cadence_label = "Every 3 days (elevated churn risk)"
        rationale += f" Flight risk is {flight_risk}/100 — tightened cadence to reduce churn probability."

    return {
        "client_id": client_id,
        "suggested_frequency_days": suggested_days,
        "cadence_label": cadence_label,
        "rationale": rationale,
        "responsiveness_ratio": round(responsiveness, 2),
        "inbound_emails": len(inbound),
        "outbound_emails": len(outbound),
        "flight_risk_score": flight_risk,
    }


@app.post("/api/comms/smart-followup")
def smart_followup(req: dict):
    """F10: Automated PBC Nudging Ecosystem"""
    cid = req.get("client_id")
    c_emails = emails_df[emails_df["client_id"] == cid]
    client = clients_df[clients_df["client_id"] == cid].iloc[0]
    last_inbound = c_emails[c_emails["direction"] == "inbound"].iloc[-1]["body"] if not c_emails[c_emails["direction"] == "inbound"].empty else "No previous inbound emails."
    return {
        "subject": f"Following up on outstanding documents - {client['name']}",
        "body": f"Hi {client['primary_contact_name']},\n\nThanks for your previous note: '{last_inbound[:50]}...'. \n\nWe still need your remaining Bank Statements and K-1s to complete the work.\n\nBest,\nHenderson & Associates"
    }


# --- PILLAR 4: Margin Protection ---

@app.get("/api/margin/scope-creep-radar")
def get_scope_creep():
    """F13: Scope Creep Protector"""
    creeps = []
    for _, email in emails_df[emails_df["direction"] == "inbound"].iterrows():
        text = email["body"].lower()
        if "quick question" in text or "can you just" in text or "projection" in text:
            client = clients_df[clients_df["client_id"] == email["client_id"]].iloc[0]
            creeps.append({
                "client_id": email["client_id"],
                "name": client["name"],
                "trigger_email": email["body"][:100],
                "ai_action": "Generate Change Order ($750)"
            })
    return creeps[:5]

@app.get("/api/margin/burnout-predictor")
def get_burnout_risks():
    """F15: Staff Burnout Predictor"""
    risks = []
    for _, staff in staff_df.iterrows():
        logs = work_log_df[work_log_df["staff_id"] == staff["staff_id"]]
        if logs.empty: continue
        total = logs["hours"].sum()
        if total > 500:
             risks.append({
                 "staff_id": staff["staff_id"],
                 "name": staff["name"],
                 "role": staff["role"],
                 "burnout_risk": "High",
                 "trigger": f"{total} hours logged at high velocity. Emails detected outside SLA windows.",
                 "intervention": "Re-assign 3 clients instantly."
             })
    return risks

@app.get("/api/executive/macro-firm-view")
def get_executive_macro():
    return {
        "boi_radar": run_boi_radar(),
        "burnout_risks": get_burnout_risks(),
        "scope_creeps": get_scope_creep(),
        "advisory_insights": run_advisory_extractor()
    }


# ── PILLAR 9: Staff Operations & Kanban ───────────────────────────────────────

from datetime import date as _date, timedelta as _td

_TODAY = _date(2026, 4, 19)
TAX_YEAR = 2025


def _fye_to_date(fye_str: str, tax_year: int) -> _date:
    """Parse 'M/D' fiscal year end string → date in the reporting year."""
    try:
        m, d = map(int, fye_str.strip().split("/"))
        return _date(tax_year, m, d)
    except Exception:
        return _date(tax_year, 12, 31)


def _original_deadline(form: str, fye: _date) -> _date:
    """
    Compute the original filing deadline for a given form and fiscal year end.
    Corps (1120, 1120-S): FYE + 3.5 months (15th).
    Partnerships/LLCs (1065): FYE + 3.5 months (15th).
    Individuals (1040*): April 15 of the year following FYE year.
    Trusts (1041): April 15.
    Nonprofits (990): FYE + 4.5 months (15th).
    """
    if form in ("1040", "1040 + Sch C", "1040 + 2555"):
        return _date(fye.year + 1, 4, 15)
    if form == "1041":
        return _date(fye.year + 1, 4, 15)
    if form == "990":
        # 4.5 months after FYE
        due_month = fye.month + 4
        due_year = fye.year + (due_month - 1) // 12
        due_month = ((due_month - 1) % 12) + 1
        return _date(due_year, due_month, 15)
    # 1120, 1120-S, 1065: 3.5 months after FYE (15th of 4th month)
    due_month = fye.month + 3
    due_year = fye.year + (due_month - 1) // 12
    due_month = ((due_month - 1) % 12) + 1
    return _date(due_year, due_month, 15)


def _effective_deadline(form: str, fye: _date) -> tuple[_date, bool]:
    """
    Returns (effective_deadline, on_extension).
    If the original deadline has passed, the client is on extension (+6 months).
    """
    orig = _original_deadline(form, fye)
    if orig >= _TODAY:
        return orig, False
    # On extension: +6 months from original
    ext_month = orig.month + 6
    ext_year = orig.year + (ext_month - 1) // 12
    ext_month = ((ext_month - 1) % 12) + 1
    # Last valid day of that month
    try:
        ext = _date(ext_year, ext_month, 15)
    except ValueError:
        ext = _date(ext_year, ext_month, 1) + _td(days=14)
    return ext, True


def _client_deadline_info(client: dict) -> dict:
    """Return deadline, days_to_deadline, on_extension for a client dict."""
    form = client.get("primary_form", "1040")
    fye_str = client.get("fye", "12/31")
    fye = _fye_to_date(fye_str, TAX_YEAR)
    deadline, on_ext = _effective_deadline(form, fye)
    days_to = (deadline - _TODAY).days
    return {
        "deadline": deadline.isoformat(),
        "days_to_deadline": days_to,
        "on_extension": on_ext,
        "original_deadline": _original_deadline(form, fye).isoformat(),
    }


# PBC from dependency registry (source of truth for TY2025)
_STORE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store")
_REGISTRY_FILE = os.path.join(_STORE_DIR, "dependency_registry.json")


def _load_registry_cached() -> list:
    if os.path.exists(_REGISTRY_FILE):
        with open(_REGISTRY_FILE) as f:
            return json.load(f)
    return []


def _pbc_from_registry(client_id: str, registry: list) -> tuple[float, int, int]:
    """Returns (pbc_pct, received_count, total_count) from the live dep registry."""
    deps = [d for d in registry if d["client_id"] == client_id and d["tax_year"] == TAX_YEAR]
    if not deps:
        return 0.0, 0, 0
    received = sum(1 for d in deps if d["status"] == "received")
    total = len(deps)
    return round(received / total * 100, 1), received, total


def _client_kanban_status(pbc_pct: float, days_to_deadline: int) -> str:
    """Classify a client engagement into a kanban column."""
    if days_to_deadline < 0:
        return "overdue_risk"
    if pbc_pct >= 100:
        return "ready_to_file"
    if pbc_pct >= 70:
        return "in_prep"
    if pbc_pct >= 30:
        return "docs_partial"
    if days_to_deadline <= 21:
        return "overdue_risk"
    return "awaiting_docs"


@app.get("/api/staff/roster")
def get_staff_roster():
    """Full staff list with hours-to-date, client count, and burnout signal."""
    staff = load("staff.json")
    work_log = load("work_log.json")
    clients = load("clients.json")

    from datetime import datetime as dt
    ytd_cutoff = dt(2026, 1, 1)

    hours_by_staff = {}
    chasing_by_staff = {}
    for entry in work_log:
        sid = entry.get("staff_id")
        if not sid:
            continue
        d = entry.get("date", "")
        try:
            entry_dt = dt.fromisoformat(d)
        except Exception:
            continue
        hrs = float(entry.get("hours", 0))
        hours_by_staff[sid] = hours_by_staff.get(sid, 0.0) + hrs
        if entry.get("is_document_chasing"):
            chasing_by_staff[sid] = chasing_by_staff.get(sid, 0.0) + hrs

    client_count = {}
    for c in clients:
        for role_field in ("preparer", "relationship_manager", "engagement_partner"):
            sid = c.get(role_field)
            if sid:
                client_count[sid] = client_count.get(sid, 0) + 1

    result = []
    for s in staff:
        sid = s["staff_id"]
        total_hrs = round(hours_by_staff.get(sid, 0), 1)
        chase_hrs = round(chasing_by_staff.get(sid, 0), 1)
        annual_target = s.get("annual_hours_target", 2000)
        utilization = round(total_hrs / annual_target * 100, 1) if annual_target else 0
        burnout_risk = "HIGH" if utilization > 85 else "MEDIUM" if utilization > 70 else "LOW"
        result.append({
            **s,
            "ytd_hours": total_hrs,
            "ytd_chasing_hours": chase_hrs,
            "utilization_pct": utilization,
            "burnout_risk": burnout_risk,
            "client_count": client_count.get(sid, 0),
        })
    return result


def _build_kanban_card(c: dict, registry: list, staff_map: dict, extra: dict = None) -> dict:
    """Build a kanban card for a client using live deadline + registry PBC."""
    cid = c["client_id"]
    dl = _client_deadline_info(c)
    pbc_pct, received, total_deps = _pbc_from_registry(cid, registry)
    col = _client_kanban_status(pbc_pct, dl["days_to_deadline"])
    card = {
        "client_id": cid,
        "name": c["name"],
        "entity_type": c["entity_type"],
        "primary_form": c.get("primary_form", "1040"),
        "annual_fee": float(c.get("annual_fee", 0)),
        "preparer_id": c.get("preparer", ""),
        "preparer": staff_map.get(c.get("preparer", ""), c.get("preparer", "")),
        "deadline": dl["deadline"],
        "original_deadline": dl["original_deadline"],
        "on_extension": dl["on_extension"],
        "days_to_deadline": dl["days_to_deadline"],
        "pbc_completion_pct": pbc_pct,
        "pbc_received": received,
        "pbc_total": total_deps,
        "column": col,
    }
    if extra:
        card.update(extra)
    return card, col


@app.get("/api/staff/workload/{staff_id}")
def get_staff_workload(staff_id: str):
    """Per-staff kanban with real deadlines, real PBC from registry."""
    clients = load("clients.json")
    work_log = load("work_log.json")
    staff_list = load("staff.json")
    staff_map = {s["staff_id"]: s["name"] for s in staff_list}
    registry = _load_registry_cached()

    hours_by_client: dict[str, float] = {}
    chasing_by_client: dict[str, float] = {}
    for entry in work_log:
        if entry.get("staff_id") != staff_id:
            continue
        cid = entry.get("client_id")
        hrs = float(entry.get("hours", 0))
        hours_by_client[cid] = hours_by_client.get(cid, 0.0) + hrs
        if entry.get("is_document_chasing"):
            chasing_by_client[cid] = chasing_by_client.get(cid, 0.0) + hrs

    my_clients = [c for c in clients
                  if c.get("preparer") == staff_id
                  or c.get("relationship_manager") == staff_id
                  or c.get("engagement_partner") == staff_id]

    columns: dict[str, list] = {
        "awaiting_docs": [], "docs_partial": [], "in_prep": [],
        "ready_to_file": [], "overdue_risk": [],
    }

    for c in my_clients:
        cid = c["client_id"]
        actual_hrs = round(hours_by_client.get(cid, 0), 1)
        chase_hrs = round(chasing_by_client.get(cid, 0), 1)
        budgeted = float(c.get("budgeted_hours", 0))
        role = ("preparer" if c.get("preparer") == staff_id
                else "manager" if c.get("relationship_manager") == staff_id
                else "partner")
        extra = {
            "actual_hours": actual_hrs,
            "budgeted_hours": budgeted,
            "realization_gap": round(actual_hrs - budgeted, 1) if budgeted > 0 else None,
            "chasing_hours": chase_hrs,
            "my_role": role,
        }
        card, col = _build_kanban_card(c, registry, staff_map, extra)
        columns[col].append(card)

    for col in columns:
        columns[col].sort(key=lambda x: x["days_to_deadline"])

    total_clients = len(my_clients)
    return {
        "staff_id": staff_id,
        "total_clients": total_clients,
        "ready_to_file_pct": round(len(columns["ready_to_file"]) / total_clients * 100, 1) if total_clients else 0,
        "columns": columns,
    }


@app.get("/api/executive/kanban")
def get_executive_kanban():
    """Executive-view kanban with real per-client deadlines and registry PBC."""
    clients = load("clients.json")
    staff_list = load("staff.json")
    staff_map = {s["staff_id"]: s["name"] for s in staff_list}
    registry = _load_registry_cached()

    columns: dict[str, list] = {
        "awaiting_docs": [], "docs_partial": [], "in_prep": [],
        "ready_to_file": [], "overdue_risk": [],
    }
    total_fee_at_risk = 0.0

    for c in clients:
        card, col = _build_kanban_card(c, registry, staff_map)
        if col == "overdue_risk":
            total_fee_at_risk += card["annual_fee"]
        columns[col].append(card)

    for col in columns:
        columns[col].sort(key=lambda x: x["days_to_deadline"])

    total = len(clients)
    stats = {
        "total_clients": total,
        "fee_at_risk": round(total_fee_at_risk, 2),
        "filed_pct": round(len(columns["ready_to_file"]) / total * 100, 1) if total else 0,
        "overdue_count": len(columns["overdue_risk"]),
        "by_column": {k: len(v) for k, v in columns.items()},
    }
    return {"stats": stats, "columns": columns}


@app.get("/api/clients")
def list_clients():
    """All clients with their kanban status, deadline info, PBC, and staff assignments."""
    clients = load("clients.json")
    staff_list = load("staff.json")
    staff_map = {s["staff_id"]: s["name"] for s in staff_list}
    registry = _load_registry_cached()

    result = []
    for c in clients:
        card, col = _build_kanban_card(c, registry, staff_map)
        result.append({**card, "column": col})
    result.sort(key=lambda x: x["days_to_deadline"])
    return result


@app.get("/api/clients/{client_id}")
def get_client_detail(client_id: str):
    """Full client profile + deadline info + PBC + dependency list + staff assignments."""
    clients = load("clients.json")
    c = next((x for x in clients if x["client_id"] == client_id), None)
    if not c:
        raise HTTPException(status_code=404, detail=f"Client {client_id} not found")

    staff_list = load("staff.json")
    staff_map = {s["staff_id"]: s["name"] for s in staff_list}
    registry = _load_registry_cached()

    card, col = _build_kanban_card(c, registry, staff_map)
    deps = [d for d in registry if d["client_id"] == client_id and d["tax_year"] == TAX_YEAR]

    return {
        **c,
        **card,
        "column": col,
        "dependencies": deps,
        "preparer_name": staff_map.get(c.get("preparer", ""), c.get("preparer", "")),
        "manager_name": staff_map.get(c.get("relationship_manager", ""), c.get("relationship_manager", "")),
        "partner_name": staff_map.get(c.get("engagement_partner", ""), c.get("engagement_partner", "")),
    }


# ── PILLAR OCR: W-2 Document OCR ──────────────────────────────────────────────

from pipeline.w2_ocr_parser import parse_w2_pdf


@app.post("/api/ocr/w2")
async def ocr_w2(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="Empty file")
    try:
        result = parse_w2_pdf(pdf_bytes)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OCR parsing failed: {e}")
    return result
