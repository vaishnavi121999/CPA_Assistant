import os
import json
import anthropic
from dotenv import load_dotenv

from pipeline.report_store import save_report
from pipeline.dependency_engine import get_client_dependencies
from pipeline.margin_engine import calculate_client_margin

_HERE = os.path.dirname(os.path.abspath(__file__))
_FDE_ROOT = os.path.dirname(_HERE)
_REPO_ROOT = os.path.dirname(_FDE_ROOT)

load_dotenv(os.path.join(_REPO_ROOT, ".env"))
anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

DATA_DIR = os.path.join(_REPO_ROOT, "mock_data", "cpa_demo_data")


def _load_data(filename: str):
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return []


def _build_report_context(client_id: str, tax_year: int) -> dict:
    """Assemble all deterministic facts before handing to the LLM."""
    clients = _load_data("clients.json")
    client = next((c for c in clients if c["client_id"] == client_id), None)
    if not client:
        return {"error": f"Client {client_id} not found"}

    # PBC completion
    receipts = _load_data("document_receipt_history.json")
    received = [r for r in receipts if r["client_id"] == client_id and r.get("tax_year") == tax_year]

    deps = get_client_dependencies(client_id, tax_year=tax_year)
    total_deps = len(deps)
    received_deps = sum(1 for d in deps if d["status"] == "received")
    pending_deps = [d["document_type"] for d in deps if d["status"] == "pending"]
    pbc_pct = round((received_deps / total_deps * 100) if total_deps else 0, 1)

    # Margin data
    margin = calculate_client_margin(client_id)

    # Recent email thread summary (last 5 inbound)
    emails = _load_data("emails.json")
    client_emails = [e for e in emails if e["client_id"] == client_id]
    recent_inbound = [e for e in client_emails if e.get("direction") == "inbound"][-5:]
    email_summaries = [
        {"date": e.get("date"), "subject": e.get("subject"), "excerpt": e.get("body", "")[:120]}
        for e in recent_inbound
    ]

    return {
        "client_profile": {
            "client_id": client_id,
            "entity_type": client.get("entity_type"),
            "primary_form": client.get("primary_form"),
            "industry": client.get("industry"),
            "services": client.get("services", []),
            "annual_fee": client.get("annual_fee"),
            "engagement_partner": client.get("engagement_partner"),
        },
        "tax_year": tax_year,
        "pbc_status": {
            "pbc_completion_pct": pbc_pct,
            "total_documents_expected": total_deps,
            "documents_received": received_deps,
            "outstanding_documents": pending_deps,
        },
        "margin_data": margin if "error" not in margin else {},
        "recent_client_emails": email_summaries,
    }


def generate_client_report(client_id: str, tax_year: int = 2024) -> dict:
    """
    Generate a structured client status report and save it with status pending_review.

    The LLM synthesises narrative sections from deterministic context assembled
    in Python. It never performs arithmetic — all numbers come pre-computed.
    The report is flagged for accountant review before any use.
    """
    ctx = _build_report_context(client_id, tax_year)
    if "error" in ctx:
        return ctx

    prompt = f"""
You are a senior CPA engagement manager preparing a concise client status report
that will be reviewed by the accountant before it is shared or acted upon.

Here is the fully assembled engagement data for this client:
{json.dumps(ctx, indent=2)}

Generate a structured report. Do NOT invent numbers — use only the data provided.
If data is missing, note it as "Not available" rather than estimating.

Return ONLY valid JSON:
{{
  "executive_summary": "2-3 sentences: current state of the engagement",
  "engagement_status": {{
    "pbc_narrative": "Plain-English summary of document collection progress",
    "readiness_to_prepare": "READY | PARTIAL | BLOCKED",
    "blocking_items": ["list of specific missing documents if any"]
  }},
  "client_relationship": {{
    "responsiveness_assessment": "Brief assessment based on email patterns",
    "open_questions": ["Any unresolved items from recent emails"]
  }},
  "margin_insight": {{
    "narrative": "1-2 sentences on time efficiency for this engagement",
    "flag_for_partner": true or false
  }},
  "recommended_actions": [
    {{
      "priority": "HIGH | MEDIUM | LOW",
      "action": "Specific action the accountant should take"
    }}
  ],
  "flags_for_review": ["Any items the accountant must verify before this report is used"]
}}
"""

    model = os.getenv("LLM_MODEL", "claude-3-opus-20240229")
    print(f"\n[Report Agent] Generating report for {client_id} tax year {tax_year}...")

    response = anthropic_client.messages.create(
        model=model,
        max_tokens=1500,
        system="Output strictly valid JSON and nothing else. No markdown.",
        messages=[{"role": "user", "content": prompt}],
    )

    text = response.content[0].text.strip()
    if text.startswith("```json"):
        text = text[7:-3]
    elif text.startswith("```"):
        text = text[3:-3]

    try:
        report_content = json.loads(text)
    except Exception:
        return {"error": "Failed to parse report JSON", "raw": text}

    # Merge deterministic facts into the report so the accountant can verify
    report_content["source_data"] = ctx

    saved = save_report(client_id=client_id, tax_year=tax_year, content=report_content)
    return {
        "report_id": saved["report_id"],
        "client_id": client_id,
        "tax_year": tax_year,
        "status": "pending_review",
        "generated_at": saved["generated_at"],
        "report": report_content,
    }
