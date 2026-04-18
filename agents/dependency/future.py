"""
Dependency prediction agent — Claude-based agentic implementation.

Replaces the prior rule-based approach with a genuine LLM agent:
- Given a client profile, prior-year document inventory, and legislative context
  (legislative_updates from cpa_demo_data), Claude reasons about what documents
  are likely needed this year and returns structured suggestions.
- Uses MCP tool-use pattern: Claude is forced to call `suggest_dependencies`
  with structured output rather than returning free prose.
- A2A interface: this agent is called by the Celery task after extraction and
  receives its input from the ExtractionAgent's output.

PII rules: client_slug (opaque), entity_type, filing_status, state, form kinds,
tax year — all non-PII. No SSNs, names, or amounts are passed to the LLM.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DependencySuggestion:
    kind: str
    tax_year: int
    reason: str
    confidence: float
    suggested_due_at: date | None = None


@dataclass(frozen=True)
class ClientProfile:
    """Minimal client profile for dependency prediction — no PII."""
    slug: str
    entity_type: str          # "individual" | "business"
    filing_status: str        # "single" | "mfj" | "mfs" | "hoh" | "qss" | ""
    state: str
    tax_year: int
    primary_form: str         # "1040" | "1120-S" | "1065" | "1040 + Sch C" etc.
    received_form_kinds: list[str]   # form_kinds already uploaded this year
    prior_year_form_kinds: list[str] # form_kinds from the prior tax year


# Tool definition for Claude (MCP tool-use pattern).
_SUGGEST_TOOL: dict[str, Any] = {
    "name": "suggest_dependencies",
    "description": (
        "Output a list of likely-needed tax documents for this client based on their profile "
        "and prior-year document history. Each suggestion must have a reason grounded in "
        "US tax law or prior-year patterns — never guess without basis."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "suggestions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "kind": {
                            "type": "string",
                            "description": "Document kind (e.g. w2, 1099_nec, 1099_int, 1099_div, 1099_b, 1099_r, 1098, k1, statement)",
                        },
                        "reason": {
                            "type": "string",
                            "description": "Concise reason why this document is expected (cite prior-year pattern or tax rule)",
                        },
                        "confidence": {
                            "type": "number",
                            "minimum": 0.0,
                            "maximum": 1.0,
                            "description": "Confidence that this document will be needed (0.0-1.0)",
                        },
                        "suggested_due_days": {
                            "type": "integer",
                            "description": "Days from Jan 1 of the tax year by which this is typically available (e.g. W-2 = 31, 1099-INT = 45)",
                        },
                    },
                    "required": ["kind", "reason", "confidence"],
                },
            }
        },
        "required": ["suggestions"],
    },
}


def suggest_future_dependencies(
    profile: ClientProfile,
    *,
    api_key: str,
    model: str = "claude-haiku-4-5-20251001",
) -> list[DependencySuggestion]:
    """
    Use Claude to predict likely-needed documents for a client this tax year.

    Returns suggestions excluding any form_kinds already uploaded (received_form_kinds).
    Claude reasons over the client's entity type, filing status, prior-year inventory,
    and US tax document deadlines.
    """
    import anthropic

    already_received = set(profile.received_form_kinds)
    prior_kinds_str = ", ".join(profile.prior_year_form_kinds) if profile.prior_year_form_kinds else "none"
    received_str = ", ".join(sorted(already_received)) if already_received else "none yet"

    system_prompt = (
        "You are a US tax document analyst for a CPA firm. "
        "Given a client's profile and their prior-year document history, identify which "
        "tax documents they will likely need for the current year. "
        "Reason from US tax law, IRS filing deadlines, and prior-year patterns. "
        "Do NOT suggest documents that have already been received. "
        "Do NOT include PII (names, SSNs, amounts) in your reasoning — use form types only."
    )

    user_prompt = (
        f"Client profile:\n"
        f"- Entity type: {profile.entity_type}\n"
        f"- Filing status: {profile.filing_status or 'N/A'}\n"
        f"- State: {profile.state or 'N/A'}\n"
        f"- Primary tax form: {profile.primary_form}\n"
        f"- Tax year: {profile.tax_year}\n\n"
        f"Prior year ({profile.tax_year - 1}) document kinds received: {prior_kinds_str}\n"
        f"Current year ({profile.tax_year}) documents already received: {received_str}\n\n"
        "Suggest documents still needed for the current tax year. "
        "Exclude any document type already in the 'already received' list."
    )

    client = anthropic.Anthropic(api_key=api_key)
    try:
        response = client.messages.create(
            model=model,
            max_tokens=1024,
            system=system_prompt,
            tools=[_SUGGEST_TOOL],
            tool_choice={"type": "any"},
            messages=[{"role": "user", "content": user_prompt}],
        )
    except Exception as e:
        logger.error("DependencyAgent API call failed: %s", type(e).__name__)
        return []

    # Extract tool_use block.
    tool_input: dict[str, Any] = {}
    for block in response.content:
        if block.type == "tool_use":
            tool_input = block.input or {}
            break

    raw_suggestions = tool_input.get("suggestions", [])
    results: list[DependencySuggestion] = []
    year = profile.tax_year

    for s in raw_suggestions:
        if not isinstance(s, dict):
            continue
        kind = s.get("kind", "")
        if not kind or kind in already_received:
            continue
        reason = s.get("reason", "")
        conf = float(s.get("confidence", 0.5))
        due_days = s.get("suggested_due_days")
        due_date: date | None = None
        if isinstance(due_days, int) and 1 <= due_days <= 365:
            try:
                from datetime import timedelta
                due_date = date(year, 1, 1) + timedelta(days=due_days - 1)
            except (ValueError, OverflowError):
                due_date = None

        results.append(DependencySuggestion(
            kind=kind,
            tax_year=year,
            reason=reason,
            confidence=max(0.0, min(1.0, conf)),
            suggested_due_at=due_date,
        ))

    results.sort(key=lambda s: s.confidence, reverse=True)
    return results
