"""
MCP (Model Context Protocol) tool definitions for CPA Assistant agents.

These tool definitions follow the Anthropic MCP tool-calling pattern:
each tool is a JSON schema definition passed to Claude's `tools` parameter.
Claude decides which tools to call based on the task; our handlers execute
the calls and return results back to the conversation.

Tools exposed:
- get_client_documents(client_id, tax_year): list Document metadata for a client
- get_extracted_fields(document_id): list ExtractedField rows for a document
- get_prior_year_forms(client_id, tax_year): list prior-year form kinds
- search_legislative_updates(topic): search cpa_demo_data legislative context
- get_client_profile(client_id): non-PII client metadata

All handlers enforce firm scoping: they accept a `firm_id` constraint so
results are always within the requesting firm's tenant boundary.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Path to cpa_demo_data legislative context.
_DEMO_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "mock_data" / "cpa_demo_data"


# ---------------------------------------------------------------------------
# Tool schemas (Anthropic MCP format)
# ---------------------------------------------------------------------------

TOOL_GET_CLIENT_DOCUMENTS: dict[str, Any] = {
    "name": "get_client_documents",
    "description": "List documents uploaded for a specific client and tax year. Returns metadata only (no bytes, no PII).",
    "input_schema": {
        "type": "object",
        "properties": {
            "client_id": {"type": "string", "description": "Client UUID"},
            "tax_year": {"type": "integer", "description": "Tax year (e.g. 2024)"},
        },
        "required": ["client_id", "tax_year"],
    },
}

TOOL_GET_EXTRACTED_FIELDS: dict[str, Any] = {
    "name": "get_extracted_fields",
    "description": "Get extracted field values for a document that has been processed by the extraction pipeline.",
    "input_schema": {
        "type": "object",
        "properties": {
            "document_id": {"type": "string", "description": "Document UUID"},
        },
        "required": ["document_id"],
    },
}

TOOL_GET_PRIOR_YEAR_FORMS: dict[str, Any] = {
    "name": "get_prior_year_forms",
    "description": "Get the list of form kinds received for a client in the prior tax year.",
    "input_schema": {
        "type": "object",
        "properties": {
            "client_id": {"type": "string", "description": "Client UUID"},
            "current_tax_year": {"type": "integer", "description": "Current tax year; function queries year-1"},
        },
        "required": ["client_id", "current_tax_year"],
    },
}

TOOL_SEARCH_LEGISLATIVE_UPDATES: dict[str, Any] = {
    "name": "search_legislative_updates",
    "description": "Search IRS/Treasury legislative updates relevant to a tax topic. Returns excerpts from the firm's legislative update feed.",
    "input_schema": {
        "type": "object",
        "properties": {
            "topic": {"type": "string", "description": "Tax topic to search (e.g. 'retirement contributions 2024')"},
        },
        "required": ["topic"],
    },
}

TOOL_GET_CLIENT_PROFILE: dict[str, Any] = {
    "name": "get_client_profile",
    "description": "Get non-PII client profile: entity type, filing status, state, primary tax form.",
    "input_schema": {
        "type": "object",
        "properties": {
            "client_id": {"type": "string", "description": "Client UUID"},
        },
        "required": ["client_id"],
    },
}

# All tools for an agent that needs full CRM context.
ALL_TOOLS: list[dict[str, Any]] = [
    TOOL_GET_CLIENT_DOCUMENTS,
    TOOL_GET_EXTRACTED_FIELDS,
    TOOL_GET_PRIOR_YEAR_FORMS,
    TOOL_SEARCH_LEGISLATIVE_UPDATES,
    TOOL_GET_CLIENT_PROFILE,
]


# ---------------------------------------------------------------------------
# Tool handlers
# ---------------------------------------------------------------------------

def handle_get_client_documents(client_id: str, tax_year: int, firm_id: str) -> str:
    """Return JSON list of document metadata for a client+year within the firm."""
    try:
        from documents.models import Document
        docs = Document.objects.filter(
            firm_id=firm_id,
            client_id=client_id,
            tax_year=tax_year,
        ).values("id", "form_kind", "status", "uploaded_at", "size_bytes")
        return json.dumps([
            {
                "id": str(d["id"]),
                "form_kind": d["form_kind"],
                "status": d["status"],
                "size_bytes": d["size_bytes"],
            }
            for d in docs
        ])
    except Exception as e:
        logger.error("handle_get_client_documents: %s", e)
        return json.dumps({"error": str(e)})


def handle_get_extracted_fields(document_id: str, firm_id: str) -> str:
    """Return JSON list of extracted fields for a document within the firm."""
    try:
        from documents.models import ExtractedField
        fields = ExtractedField.objects.filter(
            document_id=document_id,
            firm_id=firm_id,
        ).values("key", "value_text", "value_minor_units", "confidence", "review_status")
        return json.dumps([
            {
                "key": f["key"],
                "value_text": f["value_text"],
                "value_minor_units": f["value_minor_units"],
                "confidence": f["confidence"],
                "review_status": f["review_status"],
            }
            for f in fields
        ])
    except Exception as e:
        logger.error("handle_get_extracted_fields: %s", e)
        return json.dumps({"error": str(e)})


def handle_get_prior_year_forms(client_id: str, current_tax_year: int, firm_id: str) -> str:
    """Return form kinds received for a client in the prior year."""
    try:
        from documents.models import Document
        prior_year = current_tax_year - 1
        form_kinds = list(
            Document.objects.filter(
                firm_id=firm_id,
                client_id=client_id,
                tax_year=prior_year,
            ).values_list("form_kind", flat=True).distinct()
        )
        return json.dumps({"tax_year": prior_year, "form_kinds": form_kinds})
    except Exception as e:
        logger.error("handle_get_prior_year_forms: %s", e)
        return json.dumps({"error": str(e)})


def handle_search_legislative_updates(topic: str) -> str:
    """Search the demo data legislative_updates.json for relevant entries."""
    try:
        updates_path = _DEMO_DATA_DIR / "legislative_updates.json"
        if not updates_path.exists():
            return json.dumps([])
        with open(updates_path) as f:
            updates: list[dict] = json.load(f)
        topic_lower = topic.lower()
        matches = [
            u for u in updates
            if topic_lower in json.dumps(u).lower()
        ][:3]  # Return at most 3 matches.
        # Strip any PII-risk fields before returning.
        safe = [
            {k: v for k, v in u.items() if k not in ("client_id", "taxpayer_id")}
            for u in matches
        ]
        return json.dumps(safe)
    except Exception as e:
        logger.error("handle_search_legislative_updates: %s", e)
        return json.dumps([])


def handle_get_client_profile(client_id: str, firm_id: str) -> str:
    """Return non-PII client profile."""
    try:
        from clients.models import Client
        client = Client.objects.filter(firm_id=firm_id, pk=client_id).values(
            "slug", "entity_type", "filing_status", "state", "fiscal_year_end_month"
        ).first()
        if client is None:
            return json.dumps({"error": "client not found"})
        return json.dumps(dict(client))
    except Exception as e:
        logger.error("handle_get_client_profile: %s", e)
        return json.dumps({"error": str(e)})


def dispatch_tool_call(tool_name: str, tool_input: dict, firm_id: str) -> str:
    """Route a Claude tool_use call to the appropriate handler."""
    if tool_name == "get_client_documents":
        return handle_get_client_documents(
            client_id=tool_input["client_id"],
            tax_year=tool_input["tax_year"],
            firm_id=firm_id,
        )
    if tool_name == "get_extracted_fields":
        return handle_get_extracted_fields(
            document_id=tool_input["document_id"],
            firm_id=firm_id,
        )
    if tool_name == "get_prior_year_forms":
        return handle_get_prior_year_forms(
            client_id=tool_input["client_id"],
            current_tax_year=tool_input["current_tax_year"],
            firm_id=firm_id,
        )
    if tool_name == "search_legislative_updates":
        return handle_search_legislative_updates(topic=tool_input["topic"])
    if tool_name == "get_client_profile":
        return handle_get_client_profile(
            client_id=tool_input["client_id"],
            firm_id=firm_id,
        )
    return json.dumps({"error": f"unknown tool: {tool_name}"})
