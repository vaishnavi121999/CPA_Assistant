import os
import json
from collections import defaultdict

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(os.path.dirname(_HERE))
DATA_DIR = os.path.join(_REPO_ROOT, "mock_data", "cpa_demo_data")

# Until clients.json gains a `budgeted_hours` field (see data_requirements.md),
# we derive a proxy budget: annual_fee / DEFAULT_BILLING_RATE.
DEFAULT_BILLING_RATE = 200.0


def _load(filename: str):
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return []


def calculate_doc_chasing_margin() -> dict:
    """
    Firm-wide document-chasing P&L.

    For each client, separates hours logged as document-chasing from productive
    (billable prep/review) hours.  Computes:
      - chasing_cost  = chasing_hours × actual billable_rate per log entry
      - budget_hours  = annual_fee / DEFAULT_BILLING_RATE  (proxy until data is available)
      - realization_gap = (total_hours - budget_hours) when total_hours > budget_hours
      - net_margin    = annual_fee − chasing_cost

    All arithmetic is deterministic Python — no LLM involved.
    """
    work_log = _load("work_log.json")
    clients = _load("clients.json")
    client_map = {c["client_id"]: c for c in clients}

    stats = defaultdict(lambda: {
        "total_hours": 0.0,
        "chasing_hours": 0.0,
        "productive_hours": 0.0,
        "chasing_cost": 0.0,
        "total_billed": 0.0,
    })

    for entry in work_log:
        cid = entry.get("client_id")
        if not cid:
            continue
        hours = float(entry.get("hours", 0))
        billed = float(entry.get("amount_billed", 0))
        rate = float(entry.get("billable_rate", DEFAULT_BILLING_RATE))
        is_chasing = bool(entry.get("is_document_chasing", False))

        stats[cid]["total_hours"] += hours
        stats[cid]["total_billed"] += billed
        if is_chasing:
            stats[cid]["chasing_hours"] += hours
            stats[cid]["chasing_cost"] += hours * rate
        else:
            stats[cid]["productive_hours"] += hours

    rows = []
    firm = {
        "total_chasing_hours": 0.0,
        "total_chasing_cost": 0.0,
        "total_productive_hours": 0.0,
        "total_annual_fees": 0.0,
        "total_billed": 0.0,
        "clients_analyzed": 0,
    }

    for cid, s in stats.items():
        client = client_map.get(cid, {})
        annual_fee = float(client.get("annual_fee", 0))
        # Use real budgeted_hours from clients.json (Gap 6 resolved); fallback to proxy
        budget_hours = float(client.get("budgeted_hours") or (annual_fee / DEFAULT_BILLING_RATE))

        chasing_pct = (s["chasing_hours"] / s["total_hours"] * 100) if s["total_hours"] > 0 else 0.0
        realization_gap = max(0.0, s["total_hours"] - budget_hours)
        net_margin = annual_fee - s["chasing_cost"]

        if chasing_pct > 30:
            risk = "HIGH"
        elif chasing_pct > 15:
            risk = "MEDIUM"
        else:
            risk = "LOW"

        rows.append({
            "client_id": cid,
            "client_name": client.get("name", cid),
            "entity_type": client.get("entity_type", ""),
            "preparer": client.get("preparer", ""),
            "annual_fee": round(annual_fee, 2),
            "budget_hours_proxy": round(budget_hours, 2),
            "total_hours": round(s["total_hours"], 2),
            "productive_hours": round(s["productive_hours"], 2),
            "chasing_hours": round(s["chasing_hours"], 2),
            "chasing_pct_of_total": round(chasing_pct, 1),
            "chasing_cost": round(s["chasing_cost"], 2),
            "realization_gap_hours": round(realization_gap, 2),
            "net_margin_after_chasing": round(net_margin, 2),
            "margin_at_risk": risk,
        })

        firm["total_chasing_hours"] += s["chasing_hours"]
        firm["total_chasing_cost"] += s["chasing_cost"]
        firm["total_productive_hours"] += s["productive_hours"]
        firm["total_annual_fees"] += annual_fee
        firm["total_billed"] += s["total_billed"]
        firm["clients_analyzed"] += 1

    # Round firm totals
    for k in list(firm.keys()):
        if isinstance(firm[k], float):
            firm[k] = round(firm[k], 2)

    firm["chasing_cost_as_pct_of_fees"] = round(
        (firm["total_chasing_cost"] / firm["total_annual_fees"] * 100)
        if firm["total_annual_fees"] > 0 else 0.0,
        1,
    )
    firm["estimated_recoverable_revenue"] = round(firm["total_chasing_cost"], 2)

    rows.sort(key=lambda x: x["chasing_cost"], reverse=True)

    return {
        "firm_summary": firm,
        "high_risk_clients": [r for r in rows if r["margin_at_risk"] == "HIGH"],
        "all_clients": rows,
    }


def calculate_client_margin(client_id: str) -> dict:
    """Single-client view of the doc-chasing margin breakdown."""
    full = calculate_doc_chasing_margin()
    match = next((c for c in full["all_clients"] if c["client_id"] == client_id), None)
    if not match:
        return {"error": f"No work log data found for client {client_id}"}
    return match
