"""
Report generation agent — Claude-based agentic implementation.

Generates client-facing tax summaries and internal engagement reports using
Claude Haiku 4.5. The agent:
1. Receives structured data (extracted fields, client metadata — no raw PII).
2. Calls Claude with a `generate_report` tool (MCP tool-use pattern) that
   forces structured markdown output with section headings.
3. Observes firm-specific style guidelines from skills.md (if present) and
   adapts tone accordingly — this is the learning loop from CLAUDE.md M3.

A2A: this agent is called by the ReportDraft workflow after the accountant
requests generation. It does NOT auto-file — every output requires accountant
review before finalization.

PII safety: only client slug (opaque), entity type, filing status, state,
and aggregated financial summaries (no SSN, no TIN) enter the prompt.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from clients.models import Client

logger = logging.getLogger(__name__)


# MCP tool definition for structured report generation.
_GENERATE_TOOL: dict[str, Any] = {
    "name": "generate_report",
    "description": (
        "Generate a professional tax report for a CPA firm client. "
        "Output must be structured markdown suitable for accountant review. "
        "All dollar amounts should be formatted with commas and two decimal places. "
        "Include a disclaimer that this is a draft for accountant review."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Report title",
            },
            "executive_summary": {
                "type": "string",
                "description": "2-3 sentence summary of the client's tax situation",
            },
            "sections": {
                "type": "array",
                "description": "Report sections in order",
                "items": {
                    "type": "object",
                    "properties": {
                        "heading": {"type": "string"},
                        "content": {"type": "string"},
                    },
                    "required": ["heading", "content"],
                },
            },
            "action_items": {
                "type": "array",
                "description": "List of accountant action items / review points",
                "items": {"type": "string"},
            },
            "disclaimer": {
                "type": "string",
                "description": "Draft disclaimer for accountant review",
            },
        },
        "required": ["title", "executive_summary", "sections", "disclaimer"],
    },
}


def generate_report(
    client: "Client",
    template: str,
    tax_year: int,
    context: dict | None = None,
    *,
    api_key: str = "",
    model: str = "claude-haiku-4-5-20251001",
    skills_context: str = "",
) -> str:
    """
    Generate a report for a client using Claude Haiku 4.5.

    Args:
        client: The client (slug, entity_type, filing_status, state used — no PII).
        template: Report template name (e.g. 'tax_summary', 'engagement_letter').
        tax_year: Tax year for the report.
        context: Extracted financial data dict (aggregated, non-PII amounts).
        api_key: Anthropic API key. Falls back to Django settings if empty.
        model: Claude model ID.
        skills_context: Optional skills.md content for firm-style adaptation.

    Returns:
        Markdown-formatted report string.
    """
    if not api_key:
        from django.conf import settings
        api_key = settings.ANTHROPIC_API_KEY

    if not api_key:
        logger.warning("No Anthropic API key — falling back to template generation")
        return _template_fallback(client, template, tax_year, context or {})

    return _generate_via_claude(
        client=client,
        template=template,
        tax_year=tax_year,
        context=context or {},
        api_key=api_key,
        model=model,
        skills_context=skills_context,
    )


def _generate_via_claude(
    client: "Client",
    template: str,
    tax_year: int,
    context: dict,
    api_key: str,
    model: str,
    skills_context: str,
) -> str:
    import anthropic

    template_label = template.replace("_", " ").title()
    entity_desc = f"{client.entity_type} ({client.filing_status})" if client.filing_status else client.entity_type
    state_desc = f", {client.state} resident" if client.state else ""

    # Build financial summary from context — only aggregated amounts, no PII.
    financial_lines: list[str] = []
    money_fields = [
        ("w2_wages", "W-2 wages"),
        ("interest_income", "Interest income (1099-INT)"),
        ("dividend_income", "Dividend income (1099-DIV)"),
        ("nec_income", "Non-employee compensation (1099-NEC)"),
        ("retirement_distributions", "Retirement distributions (1099-R)"),
        ("social_security", "Social Security benefits (SSA-1099)"),
        ("capital_gains", "Capital gains (1099-B)"),
        ("mortgage_interest", "Mortgage interest paid (1098)"),
        ("partnership_income", "Partnership/S-Corp income (K-1)"),
    ]
    for key, label in money_fields:
        val = context.get(key)
        if val is not None:
            financial_lines.append(f"- {label}: ${float(val):,.2f}")

    financial_summary = "\n".join(financial_lines) if financial_lines else "No extracted amounts available yet."

    skills_block = ""
    if skills_context:
        skills_block = f"\n\nFirm style guidelines:\n{skills_context}"

    system_prompt = (
        "You are an expert CPA report writer for a US tax advisory firm. "
        "Generate professional, accurate, and client-friendly tax reports. "
        "Use clear language, avoid jargon where possible, and always flag areas "
        "that need accountant review. Format as clean markdown.{skills_block}"
    ).format(skills_block=skills_block)

    user_prompt = (
        f"Generate a {template_label} report for:\n"
        f"- Client type: {entity_desc}{state_desc}\n"
        f"- Tax year: {tax_year}\n\n"
        f"Available financial data:\n{financial_summary}\n\n"
        f"Additional context: {context.get('notes', 'None provided')}\n\n"
        "Generate the report using the generate_report tool. "
        "Include all relevant sections for this client type and template. "
        "Flag any areas where information appears incomplete."
    )

    anthro_client = anthropic.Anthropic(api_key=api_key)
    try:
        response = anthro_client.messages.create(
            model=model,
            max_tokens=2048,
            system=system_prompt,
            tools=[_GENERATE_TOOL],
            tool_choice={"type": "any"},
            messages=[{"role": "user", "content": user_prompt}],
        )
    except Exception as e:
        logger.error("ReportAgent API call failed: %s", type(e).__name__)
        return _template_fallback(client, template, tax_year, context)

    tool_input: dict[str, Any] = {}
    for block in response.content:
        if block.type == "tool_use":
            tool_input = block.input or {}
            break

    if not tool_input:
        return _template_fallback(client, template, tax_year, context)

    return _render_report_markdown(tool_input, tax_year)


def _render_report_markdown(tool_input: dict[str, Any], tax_year: int) -> str:
    lines: list[str] = []
    title = tool_input.get("title", "Tax Report")
    lines.append(f"# {title}")
    lines.append(f"**Tax Year:** {tax_year}")
    lines.append("")

    summary = tool_input.get("executive_summary", "")
    if summary:
        lines.append("## Executive Summary")
        lines.append(summary)
        lines.append("")

    for section in tool_input.get("sections", []):
        heading = section.get("heading", "")
        content = section.get("content", "")
        if heading:
            lines.append(f"## {heading}")
        if content:
            lines.append(content)
        lines.append("")

    action_items = tool_input.get("action_items", [])
    if action_items:
        lines.append("## Accountant Action Items")
        for item in action_items:
            lines.append(f"- {item}")
        lines.append("")

    disclaimer = tool_input.get("disclaimer", "")
    if disclaimer:
        lines.append("---")
        lines.append(f"*{disclaimer}*")

    return "\n".join(lines)


def _template_fallback(client: "Client", template: str, tax_year: int, context: dict) -> str:
    """Minimal fallback when no API key is available."""
    return (
        f"# {template.replace('_', ' ').title()}\n\n"
        f"**Client:** {client.slug}\n"
        f"**Tax Year:** {tax_year}\n\n"
        "Report generation requires an Anthropic API key. "
        "Please configure ANTHROPIC_API_KEY in settings.\n\n"
        "---\n*Draft — for accountant review only*"
    )
