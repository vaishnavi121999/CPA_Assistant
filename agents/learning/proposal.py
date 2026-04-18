"""
SkillsDoc proposal system for M3 learning loop.

Periodically proposes a SkillsDoc update for accountant approval (never auto-applied).
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .record import LearningEvent
    from .reporting import ReportEdit


def propose_skills_update(
    field_events: list[LearningEvent],
    report_events: list[ReportEdit],
    current_skills: str,
) -> str:
    """
    Propose a SkillsDoc update based on learning events.

    Analyzes accepted vs edited fields from M1 and accepted vs rewritten passages from M3,
    then generates a proposed update to the firm's skills documentation.

    Args:
        field_events: Learning events from field reviews (M1)
        report_events: Learning events from report edits (M3)
        current_skills: Current skills documentation content

    Returns:
        Proposed updated skills documentation (markdown format)
    """
    # For M3, this is a simplified proposal system
    # In production, this would use LLM to analyze patterns and propose updates

    proposal_lines = [current_skills]
    proposal_lines.append("\n## Proposed Updates\n")

    # Analyze field edits
    if field_events:
        proposal_lines.append("### Field Review Patterns\n")
        edited_fields = [e for e in field_events if e.action == "edited"]
        if edited_fields:
            proposal_lines.append(f"- Found {len(edited_fields)} field edits that may indicate extraction patterns to update.\n")

    # Analyze report edits
    if report_events:
        proposal_lines.append("### Report Generation Patterns\n")
        rewritten = [e for e in report_events if e.action == "rewritten"]
        if rewritten:
            proposal_lines.append(f"- Found {len(rewritten)} report rewrites that may indicate template improvements.\n")

    proposal_lines.append("\n---\n")
    proposal_lines.append("*This proposal requires accountant approval before becoming active.*\n")

    return "".join(proposal_lines)


def assert_pii_safe(content: str) -> None:
    """
    Assert that content is PII-safe (no raw SSN, EIN, etc.).

    This is used to ensure SkillsDoc updates don't leak PII.

    Args:
        content: Content to check for PII

    Raises:
        AssertionError: If PII patterns are found
    """
    # Basic PII pattern detection
    pii_patterns = [
        r"\d{3}-\d{2}-\d{4}",  # SSN pattern
        r"\d{2}-\d{7}",  # EIN pattern
    ]

    import re

    for pattern in pii_patterns:
        if re.search(pattern, content):
            raise AssertionError(f"PII pattern detected: {pattern}")
