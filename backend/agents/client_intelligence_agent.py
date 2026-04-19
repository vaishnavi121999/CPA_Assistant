"""
Unified Client Intelligence Agent.

Merges Ghost Knowledge Base (tribal knowledge wiki) and Flight Risk Analysis into
a single LLM call. Results are cached in backend/store/client_insights.json keyed
by client_id. The LLM is only called when no cached result exists or when the caller
explicitly requests a refresh.
"""
import json
import os
from datetime import datetime

import anthropic
from dotenv import load_dotenv

from pipeline.metrics_engine import execute_get_client_metrics, execute_scan_communication_sentiment

_HERE = os.path.dirname(os.path.abspath(__file__))
_FDE_ROOT = os.path.dirname(_HERE)
_REPO_ROOT = os.path.dirname(_FDE_ROOT)

load_dotenv(os.path.join(_REPO_ROOT, ".env"))
anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

DATA_DIR = os.path.join(_REPO_ROOT, "mock_data", "cpa_demo_data")
INSIGHTS_CACHE = os.path.join(_FDE_ROOT, "store", "client_insights.json")

TOOLS = [
    {
        "name": "get_client_metrics",
        "description": "Calculates KPIs: staff hours wasted chasing documents, upload counts, ignored reminders.",
        "input_schema": {
            "type": "object",
            "properties": {"client_id": {"type": "string"}},
            "required": ["client_id"],
        },
    },
    {
        "name": "scan_communication_sentiment",
        "description": "Returns recent inbound email bodies and subjects for semantic analysis.",
        "input_schema": {
            "type": "object",
            "properties": {"client_id": {"type": "string"}},
            "required": ["client_id"],
        },
    },
]


def _load_cache() -> dict:
    if os.path.exists(INSIGHTS_CACHE):
        with open(INSIGHTS_CACHE) as f:
            return json.load(f)
    return {}


def _save_cache(cache: dict) -> None:
    os.makedirs(os.path.dirname(INSIGHTS_CACHE), exist_ok=True)
    with open(INSIGHTS_CACHE, "w") as f:
        json.dump(cache, f, indent=2)


def _load_client_context(client_id: str) -> str:
    def _read(name):
        p = os.path.join(DATA_DIR, name)
        return json.load(open(p)) if os.path.exists(p) else []

    meetings = [m for m in _read("meeting_transcripts.json") if m.get("client_id") == client_id]
    emails = [e for e in _read("emails.json") if e.get("client_id") == client_id]

    ctx = "--- MEETING TRANSCRIPTS ---\n"
    for m in meetings:
        ctx += f"Date: {m.get('meeting_date')}\n{m.get('transcript', '')}\n\n"

    ctx += "--- EMAIL CORRESPONDENCE ---\n"
    for e in emails[-10:]:
        ctx += f"[{e.get('direction')}] {e.get('subject')}\n{e.get('body', '')[:200]}\n\n"

    return ctx


def _strip_fences(text: str) -> str:
    """Remove any markdown code fences from LLM output."""
    text = text.strip()
    # Remove opening fence (```json, ```JSON, ``` etc.)
    if text.startswith("```"):
        text = text[text.index("\n") + 1:] if "\n" in text else text[3:]
    # Remove closing fence
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


def analyze_client_intelligence(client_id: str, refresh: bool = False) -> dict:
    """
    Returns the unified client intelligence result.
    - refresh=False: returns from cache only; returns error dict if not cached (no LLM call).
    - refresh=True: always calls LLM and updates cache.
    """
    cache = _load_cache()

    if not refresh:
        if client_id in cache:
            return {**cache[client_id], "cached": True}
        # No cache and not requested to refresh → caller should treat as not found
        return {"error": f"No cached intelligence for client {client_id}. Use refresh=true to generate."}

    print(f"\n[Client Intelligence] Analyzing {client_id}...")

    # Phase 1: gather deterministic metrics via tool loop
    metrics = execute_get_client_metrics(client_id)
    sentiment = execute_scan_communication_sentiment(client_id)
    context_str = _load_client_context(client_id)

    model = os.getenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

    prompt = f"""You are a senior CPA practice intelligence system. A senior accountant left abruptly and a new accountant must take over client {client_id}. Analyze all available data and produce a unified intelligence report.

=== COMMUNICATION & MEETING HISTORY ===
{context_str}

=== QUANTITATIVE METRICS ===
{json.dumps(metrics, indent=2)}

=== COMMUNICATION SENTIMENT ===
{json.dumps(sentiment, indent=2)}

Return ONLY valid JSON matching this exact structure (no markdown):
{{
  "communication_preferences": "How this client prefers to be contacted and handled",
  "recent_firm_changes": ["Change 1", "Change 2"],
  "red_flags": ["Flag 1", "Flag 2"],
  "flight_risk_score": 0,
  "flight_risk_rationale": "1-2 sentences explaining the score",
  "key_relationships": "Who at the firm this client trusts and why",
  "recommended_actions": [
    {{"priority": "HIGH", "action": "Specific next step"}}
  ],
  "quirks_and_sensitivities": "Anything non-obvious a new accountant must know"
}}"""

    response = anthropic_client.messages.create(
        model=model,
        max_tokens=2048,
        system="Output ONLY valid JSON. No markdown, no prose.",
        messages=[{"role": "user", "content": prompt}],
    )

    raw = response.content[0].text
    print(f"[IntelligenceAgent] stop_reason={response.stop_reason} raw_len={len(raw)}")
    text = _strip_fences(raw)

    try:
        result = json.loads(text)
    except Exception as e:
        print(f"[IntelligenceAgent] JSON parse error: {e}\nRAW:\n{raw[:500]}")
        return {"error": "Failed to parse intelligence JSON", "raw": raw[:500]}

    result["generated_at"] = datetime.utcnow().isoformat()
    result["client_id"] = client_id

    cache[client_id] = result
    _save_cache(cache)

    return {**result, "cached": False}
