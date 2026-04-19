import os
import json
import uuid
from datetime import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
_FDE_ROOT = os.path.dirname(_HERE)

STORE_DIR = os.path.join(_FDE_ROOT, "store")
REPORTS_FILE = os.path.join(STORE_DIR, "reports_registry.json")


def _load() -> list:
    os.makedirs(STORE_DIR, exist_ok=True)
    if not os.path.exists(REPORTS_FILE):
        with open(REPORTS_FILE, "w") as f:
            json.dump([], f)
    with open(REPORTS_FILE) as f:
        return json.load(f)


def _save(data: list):
    with open(REPORTS_FILE, "w") as f:
        json.dump(data, f, indent=2, default=str)


def save_report(client_id: str, tax_year: int, content: dict) -> dict:
    """Persist a newly generated report with status pending_review."""
    reports = _load()
    report = {
        "report_id": f"RPT-{uuid.uuid4().hex[:8].upper()}",
        "client_id": client_id,
        "tax_year": tax_year,
        "generated_at": datetime.utcnow().isoformat(),
        "status": "pending_review",
        "reviewed_by": None,
        "reviewed_at": None,
        "review_notes": None,
        "content": content,
    }
    reports.append(report)
    _save(reports)
    return report


def get_client_reports(client_id: str) -> list:
    reports = _load()
    return sorted(
        [r for r in reports if r["client_id"] == client_id],
        key=lambda r: r["generated_at"],
        reverse=True,
    )


def approve_report(report_id: str, reviewed_by: str, notes: str = None) -> dict:
    reports = _load()
    for r in reports:
        if r["report_id"] == report_id:
            if r["status"] != "pending_review":
                return {"error": f"Report {report_id} is already {r['status']}"}
            r["status"] = "approved"
            r["reviewed_by"] = reviewed_by
            r["reviewed_at"] = datetime.utcnow().isoformat()
            r["review_notes"] = notes
            _save(reports)
            return {"report_id": report_id, "status": "approved"}
    return {"error": f"Report {report_id} not found"}


def reject_report(report_id: str, reviewed_by: str, notes: str) -> dict:
    reports = _load()
    for r in reports:
        if r["report_id"] == report_id:
            r["status"] = "rejected"
            r["reviewed_by"] = reviewed_by
            r["reviewed_at"] = datetime.utcnow().isoformat()
            r["review_notes"] = notes
            _save(reports)
            return {"report_id": report_id, "status": "rejected"}
    return {"error": f"Report {report_id} not found"}
