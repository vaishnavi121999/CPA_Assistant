"""
A2A (Agent-to-Agent) orchestrator.

Coordinates the CPA Assistant agent pipeline using Anthropic's multi-turn
conversation API. Implements the A2A pattern where specialized agents
communicate by passing structured context through an orchestrating Claude
conversation:

  ExtractionAgent → AnomalyAgent → DependencyAgent

Each agent in the pipeline is a Claude call with access to MCP tools
(see agents/mcp/tools.py). The orchestrator drives the conversation loop,
dispatching tool calls between turns until Claude signals completion.

This is inspired by the Anthropic A2A pattern:
- The orchestrator Claude call can use tools (get_client_documents, etc.)
- The orchestrator decides which specialized agent to invoke next
- Results flow downstream as context in subsequent turns

For M1/M2/M3 scope, the orchestrator is invoked by the Celery extraction
task to run the full pipeline for one Document. Future expansion: multi-agent
parallelism (e.g. simultaneous extraction across multiple documents).
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field as dc_field
from typing import Any

from agents.mcp.tools import ALL_TOOLS, dispatch_tool_call

logger = logging.getLogger(__name__)

MAX_TOOL_TURNS = 10  # Safety limit — prevent runaway agent loops.


@dataclass
class AgentContext:
    """Context passed between agent turns."""
    firm_id: str
    client_id: str
    document_id: str
    tax_year: int
    form_kind: str
    api_key: str
    model: str = "claude-haiku-4-5-20251001"
    # Accumulated findings from previous agent turns.
    findings: dict[str, Any] = dc_field(default_factory=dict)


@dataclass
class OrchestratorResult:
    """Final result from the orchestrator pipeline."""
    summary: str
    findings: dict[str, Any]
    action_items: list[str]
    error: str | None = None


def run_pipeline(ctx: AgentContext) -> OrchestratorResult:
    """
    Run the full extraction → anomaly → dependency A2A pipeline for one document.

    The orchestrator Claude call has access to all MCP tools and drives the
    analysis. It terminates when Claude produces a final text response
    (no more tool calls) or when MAX_TOOL_TURNS is reached.
    """
    import anthropic

    system_prompt = (
        "You are an expert CPA assistant orchestrating the analysis of a tax document. "
        "Use the available tools to:\n"
        "1. Fetch the client's extracted fields from the document\n"
        "2. Check the client's prior-year documents for comparison\n"
        "3. Search for any relevant legislative updates\n"
        "4. Identify missing dependencies (documents expected but not yet received)\n"
        "5. Summarize findings for the accountant\n\n"
        "Be specific and actionable. Reference form types and amounts (if available from extracted fields). "
        "Do not include any PII (SSNs, TINs, exact names) in your findings summary."
    )

    user_message = (
        f"Analyze tax document for client.\n"
        f"Document ID: {ctx.document_id}\n"
        f"Form kind: {ctx.form_kind}\n"
        f"Tax year: {ctx.tax_year}\n"
        f"Client ID: {ctx.client_id}\n\n"
        "Please:\n"
        "1. Retrieve the extracted fields from this document\n"
        "2. Check what forms were received last year for this client\n"
        "3. Identify any missing documents based on prior-year patterns\n"
        "4. Provide a summary with action items for the accountant"
    )

    messages: list[dict[str, Any]] = [{"role": "user", "content": user_message}]
    client = anthropic.Anthropic(api_key=ctx.api_key)

    for turn in range(MAX_TOOL_TURNS):
        try:
            response = client.messages.create(
                model=ctx.model,
                max_tokens=2048,
                system=system_prompt,
                tools=ALL_TOOLS,
                messages=messages,
            )
        except Exception as e:
            logger.error("Orchestrator turn %d failed: %s", turn, type(e).__name__)
            return OrchestratorResult(
                summary="Orchestrator failed — see logs.",
                findings={},
                action_items=[],
                error=str(e),
            )

        # Check if we're done (no tool use → final answer).
        if response.stop_reason == "end_turn":
            final_text = ""
            for block in response.content:
                if hasattr(block, "text"):
                    final_text = block.text
                    break
            return _parse_final_response(final_text, ctx)

        # Process tool calls.
        tool_results: list[dict[str, Any]] = []
        has_tool_use = False

        for block in response.content:
            if block.type == "tool_use":
                has_tool_use = True
                result = dispatch_tool_call(
                    tool_name=block.name,
                    tool_input=block.input or {},
                    firm_id=ctx.firm_id,
                )
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                })

        if not has_tool_use:
            # Model stopped without tool use or end_turn (e.g., max_tokens).
            break

        # Add the assistant's message + tool results to the conversation.
        messages.append({"role": "assistant", "content": response.content})
        messages.append({"role": "user", "content": tool_results})

    return OrchestratorResult(
        summary="Analysis completed (tool turn limit reached).",
        findings=ctx.findings,
        action_items=["Review extracted fields manually — agent pipeline reached max turns."],
    )


def _parse_final_response(text: str, ctx: AgentContext) -> OrchestratorResult:
    """Parse the orchestrator's final text response into a structured result."""
    lines = text.split("\n")
    action_items: list[str] = []
    in_actions = False

    for line in lines:
        stripped = line.strip()
        if "action item" in stripped.lower() or "action required" in stripped.lower():
            in_actions = True
        elif in_actions and stripped.startswith(("-", "*", "•", "1", "2", "3")):
            action_items.append(stripped.lstrip("-*•0123456789. "))
        elif in_actions and not stripped:
            in_actions = False

    return OrchestratorResult(
        summary=text[:500] if text else "No summary generated.",
        findings=ctx.findings,
        action_items=action_items[:10],  # cap
    )
