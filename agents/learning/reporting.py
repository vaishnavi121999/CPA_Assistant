"""
Report learning capture for M3.

Captures accepted vs rewritten passages from M3 report generation.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReportEdit:
    """An edit to a report passage."""
    original_passage: str
    rewritten_passage: str | None
    action: "accepted" | "rewritten" | "rejected"
    template: str
    tax_year: int


def capture_report_edit(
    original_passage: str,
    rewritten_passage: str | None,
    action: "accepted" | "rewritten" | "rejected",
    template: str,
    tax_year: int,
) -> ReportEdit:
    """
    Capture a report edit for learning.

    In M3, this captures accountant edits to generated reports.
    These edits feed into the learning loop that proposes SkillsDoc updates.

    Args:
        original_passage: The original generated passage
        rewritten_passage: The accountant's rewritten version (if any)
        action: What the accountant did (accepted, rewritten, or rejected)
        template: The report template used
        tax_year: The tax year for the report

    Returns:
        A ReportEdit event
    """
    return ReportEdit(
        original_passage=original_passage,
        rewritten_passage=rewritten_passage,
        action=action,
        template=template,
        tax_year=tax_year,
    )
