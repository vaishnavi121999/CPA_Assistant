import os
import json
import uuid
import threading
from datetime import datetime

_registry_lock = threading.Lock()

_HERE = os.path.dirname(os.path.abspath(__file__))
_FDE_ROOT = os.path.dirname(_HERE)
_REPO_ROOT = os.path.dirname(_FDE_ROOT)

STORE_DIR = os.path.join(_FDE_ROOT, "store")
DATA_DIR = os.path.join(_REPO_ROOT, "mock_data", "cpa_demo_data")
REGISTRY_FILE = os.path.join(STORE_DIR, "dependency_registry.json")

# Standard per-form document checklists used when no firm override exists.
# A future `required_documents.json` in mock_data can override these per client.
FORM_CHECKLISTS = {
    "1120-S": [
        "Prior Year Return (1120-S)", "Payroll Summary (941s)", "Distribution Records",
        "Shareholder Basis Records", "1099s Issued", "Business Bank Statements",
        "Shareholder Health Insurance",
    ],
    "1065": [
        "Prior Year Return (1065)", "Partnership Agreement", "K-1 Worksheets",
        "Business Bank Statements", "1099s Issued", "Payroll Summary (941s)",
    ],
    "1120": [
        "Prior Year Return (1120)", "Business Bank Statements", "Payroll Summary (941s)",
        "1099s Issued", "Fixed Asset Schedule", "Loan Statements",
    ],
    "1040": [
        "W-2s", "1099-NEC", "1099-INT", "1099-DIV",
        "Mortgage Interest Statement (1098)", "Prior Year Return (1040)",
    ],
    "1040 + Sch C": [
        "W-2s", "1099-NEC", "Business Bank Statements",
        "Prior Year Return (1040)", "Vehicle Mileage Log", "Home Office Documentation",
    ],
    "1040 + 2555": [
        "W-2s (Foreign)", "Foreign Tax Paid Statements",
        "Prior Year Return (1040)", "Employer Certificate of Foreign Posting",
    ],
    "1041": [
        "Prior Year Return (1041)", "Trust Agreement",
        "K-1 Worksheets", "Investment Account Statements",
    ],
    "990": [
        "Prior Year Return (990)", "Board Meeting Minutes",
        "Program Revenue/Expense Detail", "Grant Documentation",
    ],
}


def _load_data(filename: str):
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return []


def _load_registry() -> list:
    os.makedirs(STORE_DIR, exist_ok=True)
    if not os.path.exists(REGISTRY_FILE):
        with open(REGISTRY_FILE, "w") as f:
            json.dump([], f)
    try:
        with open(REGISTRY_FILE) as f:
            return json.load(f)
    except (json.JSONDecodeError, ValueError):
        with open(REGISTRY_FILE, "w") as f:
            json.dump([], f)
        return []


def _save_registry(data: list):
    tmp = REGISTRY_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, default=str)
    os.replace(tmp, REGISTRY_FILE)


# ── Public API ────────────────────────────────────────────────────────────────

def bootstrap_client_dependencies(client_id: str, tax_year: int = 2024) -> dict:
    """
    Idempotent: register every expected document for a client based on their primary form.
    Pre-marks anything already present in document_receipt_history as received.
    Triggers auto-reminder creation for every newly-registered pending dependency.
    """
    clients = _load_data("clients.json")
    client = next((c for c in clients if c["client_id"] == client_id), None)
    if not client:
        return {"error": f"Client {client_id} not found"}

    form = client.get("primary_form", "1040")
    checklist = FORM_CHECKLISTS.get(form, FORM_CHECKLISTS["1040"])

    receipts = _load_data("document_receipt_history.json")
    received_types = {
        r["document_type"]
        for r in receipts
        if r["client_id"] == client_id and r.get("tax_year") == tax_year
    }

    with _registry_lock:
        registry = _load_registry()
        existing_keys = {(r["client_id"], r["document_type"], r["tax_year"]) for r in registry}

        created_entries = []
        for doc_type in checklist:
            if (client_id, doc_type, tax_year) in existing_keys:
                continue

            status = "received" if doc_type in received_types else "pending"
            entry = {
                "dep_id": f"DEP-{uuid.uuid4().hex[:8].upper()}",
                "client_id": client_id,
                "tax_year": tax_year,
                "for_form": form,
                "document_type": doc_type,
                "status": status,
                "due_date": None,
                "registered_at": datetime.utcnow().isoformat(),
                "updated_at": datetime.utcnow().isoformat(),
                "reminder_frequency_days": None,
                "last_reminder_sent_at": None,
                "notes": None,
            }
            registry.append(entry)
            created_entries.append(entry)

        _save_registry(registry)

    # Auto-create one-time reminders for newly-registered pending deps
    from pipeline.reminder_engine import create_one_time_reminder
    pending_new = [e for e in created_entries if e["status"] == "pending"]
    for e in pending_new:
        create_one_time_reminder(
            client_id=client_id,
            dep_id=e["dep_id"],
            document_type=e["document_type"],
            due_date=e["due_date"],
        )

    return {
        "client_id": client_id,
        "form": form,
        "total_in_checklist": len(checklist),
        "created": len(created_entries),
        "already_existed": len(checklist) - len(created_entries),
        "pending_new": len(pending_new),
        "received_on_bootstrap": len(created_entries) - len(pending_new),
    }


def get_client_dependencies(client_id: str, tax_year: int = None) -> list:
    registry = _load_registry()
    deps = [r for r in registry if r["client_id"] == client_id]
    if tax_year:
        deps = [d for d in deps if d["tax_year"] == tax_year]
    return deps


def register_dependency(
    client_id: str,
    document_type: str,
    for_form: str,
    tax_year: int,
    due_date: str = None,
    notes: str = None,
) -> dict:
    """
    Register a single dependency. Idempotent on (client_id, document_type, tax_year).
    Auto-creates a one-time reminder when a new pending dependency is registered.
    """
    with _registry_lock:
        registry = _load_registry()
        existing = next(
            (r for r in registry
             if r["client_id"] == client_id
             and r["document_type"] == document_type
             and r["tax_year"] == tax_year),
            None,
        )
        if existing:
            return {"dep_id": existing["dep_id"], "status": "already_exists", "entry": existing}

        entry = {
            "dep_id": f"DEP-{uuid.uuid4().hex[:8].upper()}",
            "client_id": client_id,
            "tax_year": tax_year,
            "for_form": for_form,
            "document_type": document_type,
            "status": "pending",
            "due_date": due_date,
            "registered_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
            "reminder_frequency_days": None,
            "last_reminder_sent_at": None,
            "notes": notes,
        }
        registry.append(entry)
        _save_registry(registry)

    from pipeline.reminder_engine import create_one_time_reminder
    reminder = create_one_time_reminder(
        client_id=client_id,
        dep_id=entry["dep_id"],
        document_type=document_type,
        due_date=due_date,
    )

    return {"dep_id": entry["dep_id"], "status": "created", "reminder": reminder, "entry": entry}


def mark_dependency_received(dep_id: str) -> dict:
    with _registry_lock:
        registry = _load_registry()
        for entry in registry:
            if entry["dep_id"] == dep_id:
                entry["status"] = "received"
                entry["updated_at"] = datetime.utcnow().isoformat()
                _save_registry(registry)
                return {"dep_id": dep_id, "status": "received"}
    return {"error": f"Dependency {dep_id} not found"}


def set_reminder_frequency(dep_id: str, frequency_days: int) -> dict:
    """Set a recurring cron reminder for a specific dependency."""
    with _registry_lock:
        registry = _load_registry()
        target = next((r for r in registry if r["dep_id"] == dep_id), None)
        if not target:
            return {"error": f"Dependency {dep_id} not found"}

        target["reminder_frequency_days"] = frequency_days
        target["updated_at"] = datetime.utcnow().isoformat()
        _save_registry(registry)

    from pipeline.reminder_engine import set_cron_reminder
    result = set_cron_reminder(
        client_id=target["client_id"],
        dep_id=dep_id,
        document_type=target["document_type"],
        frequency_days=frequency_days,
    )
    return {"dep_id": dep_id, "reminder_frequency_days": frequency_days, "cron": result}


def get_all_pending_firm_wide(tax_year: int = 2024) -> list:
    """All pending deps across the firm — used by reminder engine and exec dashboards."""
    registry = _load_registry()
    return [r for r in registry if r["status"] == "pending" and r["tax_year"] == tax_year]
