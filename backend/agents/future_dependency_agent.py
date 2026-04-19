import os
import json
import anthropic
from dotenv import load_dotenv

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


# ── Tool implementations (deterministic Python) ───────────────────────────────

def _tool_get_client_profile(client_id: str) -> dict:
    clients = _load_data("clients.json")
    client = next((c for c in clients if c["client_id"] == client_id), None)
    if not client:
        return {"error": "Client not found"}
    return {
        "client_id": client_id,
        "entity_type": client.get("entity_type"),
        "primary_form": client.get("primary_form"),
        "also_files_1040": client.get("also_files_1040", False),
        "industry": client.get("industry"),
        "services": client.get("services", []),
        "annual_revenue_bracket": (
            "Under $500K" if client.get("annual_revenue", 0) < 500_000
            else "500K–2M" if client.get("annual_revenue", 0) < 2_000_000
            else "Over $2M"
        ),
        "fye": client.get("fye"),
        "state": client.get("state"),
    }


def _tool_get_prior_year_documents(client_id: str) -> dict:
    receipts = _load_data("document_receipt_history.json")
    client_receipts = [r for r in receipts if r["client_id"] == client_id]
    if not client_receipts:
        return {"document_history": []}

    by_year: dict = {}
    for r in client_receipts:
        yr = r.get("tax_year", "unknown")
        by_year.setdefault(yr, []).append(r.get("document_type"))

    return {
        "document_history": [
            {"tax_year": yr, "documents_received": docs}
            for yr, docs in sorted(by_year.items(), reverse=True)
        ]
    }


def _tool_get_recent_meeting_signals(client_id: str) -> dict:
    meetings = _load_data("meeting_transcripts.json")
    client_meetings = [m for m in meetings if m["client_id"] == client_id]
    if not client_meetings:
        return {"meeting_signals": "No meeting transcripts found."}

    # Return the two most recent transcripts — the LLM will extract the signals
    recent = sorted(client_meetings, key=lambda m: m.get("meeting_date", ""), reverse=True)[:2]
    return {
        "meeting_signals": [
            {"date": m.get("meeting_date"), "transcript": m.get("transcript")}
            for m in recent
        ]
    }


# ── Tool schema definitions ───────────────────────────────────────────────────

TOOLS = [
    {
        "name": "get_client_profile",
        "description": (
            "Fetch the client's structural profile: entity type, primary tax form, "
            "industry, services engaged, annual revenue bracket, and fiscal year end. "
            "Call this first."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"client_id": {"type": "string"}},
            "required": ["client_id"],
        },
    },
    {
        "name": "get_prior_year_documents",
        "description": (
            "Fetch the list of document types received from this client in each prior "
            "tax year. Use this to identify patterns — documents that consistently "
            "appear and should be expected again, and gaps that may indicate unreported activity."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"client_id": {"type": "string"}},
            "required": ["client_id"],
        },
    },
    {
        "name": "get_recent_meeting_signals",
        "description": (
            "Fetch recent meeting transcripts. Scan for forward-looking signals: "
            "new hires, planned asset sales, acquisitions, refinancing, new investors, "
            "foreign activity, significant income spikes, or new business lines. "
            "These predict which new documents or forms will be needed."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"client_id": {"type": "string"}},
            "required": ["client_id"],
        },
    },
]

_TOOL_DISPATCH = {
    "get_client_profile": _tool_get_client_profile,
    "get_prior_year_documents": _tool_get_prior_year_documents,
    "get_recent_meeting_signals": _tool_get_recent_meeting_signals,
}


# ── Orchestrator loop ─────────────────────────────────────────────────────────

def predict_future_dependencies(client_id: str) -> dict:
    """
    Agentic orchestrator loop.

    The model decides which tools to call (in any order it chooses), gathers
    profile, document history, and meeting signals, then synthesises a list of
    predicted future document dependencies the accountant should proactively
    request — before they become last-minute blockers.

    Output format:
    {
      "predicted_dependencies": [
        {
          "document_type": "Form 4562 (Depreciation)",
          "reason": "Client mentioned purchasing new equipment in Q3 2024 meeting.",
          "confidence": "HIGH | MEDIUM | LOW",
          "suggested_due_date": "YYYY-MM-DD or null",
          "action": "Request from client now / Flag for accountant review"
        }
      ],
      "summary": "2-sentence summary for the accountant"
    }
    """
    print(f"\n[FutureDep Agent] Starting proactive dependency scan for {client_id}...")

    messages = [
        {
            "role": "user",
            "content": (
                f"You are a proactive CPA engagement manager. Your job is to predict "
                f"what additional documents client {client_id} will need for their upcoming "
                f"tax filing — before the accountant thinks to ask for them.\n\n"
                f"Use the available tools to gather:\n"
                f"1. The client's profile (entity type, form, industry)\n"
                f"2. Their prior year document history\n"
                f"3. Signals from recent meeting transcripts\n\n"
                f"Then synthesise a list of PREDICTED future dependencies not already "
                f"in their standard checklist. Focus on transaction-driven documents "
                f"(asset sales, new hires, loans, foreign income, etc.) and pattern gaps "
                f"(documents that appeared in prior years but are missing this year).\n\n"
                f"Return ONLY valid JSON:\n"
                f"{{\n"
                f'  "predicted_dependencies": [\n'
                f"    {{\n"
                f'      "document_type": "string",\n'
                f'      "reason": "string",\n'
                f'      "confidence": "HIGH | MEDIUM | LOW",\n'
                f'      "suggested_due_date": "YYYY-MM-DD or null",\n'
                f'      "action": "string"\n'
                f"    }}\n"
                f"  ],\n"
                f'  "summary": "string"\n'
                f"}}"
            ),
        }
    ]

    model = os.getenv("LLM_MODEL", "claude-3-opus-20240229")
    max_loops = 8
    loop_count = 0

    while loop_count < max_loops:
        loop_count += 1

        response = anthropic_client.messages.create(
            model=model,
            max_tokens=1500,
            tools=TOOLS,
            messages=messages,
        )

        if response.stop_reason == "tool_use":
            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue

                tool_name = block.name
                tool_input = block.input
                tool_use_id = block.id

                print(f"  [FutureDep Agent] Calling tool: {tool_name}")

                fn = _TOOL_DISPATCH.get(tool_name)
                result = fn(**tool_input) if fn else {"error": f"Unknown tool: {tool_name}"}

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_use_id,
                    "content": json.dumps(result),
                })

            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})
            continue

        if response.stop_reason == "end_turn":
            print(f"  [FutureDep Agent] Synthesis complete for {client_id}.")
            text = response.content[0].text.strip()
            if text.startswith("```json"):
                text = text[7:-3]
            elif text.startswith("```"):
                text = text[3:-3]
            try:
                return {"client_id": client_id, **json.loads(text)}
            except Exception:
                return {"client_id": client_id, "error": "Failed to parse agent output", "raw": text}

    return {"client_id": client_id, "error": "Agent exceeded max tool loop iterations"}
