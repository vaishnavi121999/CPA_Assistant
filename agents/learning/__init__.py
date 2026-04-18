"""
Learning module: captures accountant edits to improve future extractions.

Per the plan, this module observes accepted vs. edited fields from M1 and
feeds into a learning loop that proposes updates to the firm's skills.md.
M1: Captures field edits from document review (no-op for M1, persistence deferred to M3).
M3: Captures accepted vs edited fields from M1 and accepted vs rewritten passages from M3.
"""
from __future__ import annotations

from dataclasses import dataclass

from .capture import FieldEdit, capture_field_edit, is_significant_edit
from .reporting import ReportEdit, capture_report_edit
from .proposal import assert_pii_safe, propose_skills_update


@dataclass(frozen=True)
class LearningEvent:
    """A learning event from an accountant's field review action."""
    field_key: str
    original_value: str
    edited_value: str | None
    action: "accepted" | "edited" | "rejected"
    form_kind: str
    tax_year: int


def record_field_review(
    field_key: str,
    original_value: str,
    edited_value: str | None,
    action: "accepted" | "edited" | "rejected",
    form_kind: str,
    tax_year: int,
) -> LearningEvent:
    """
    Record a field review action for learning.

    In M1, this is a no-op capture function that returns a LearningEvent.
    In M3, this will write to a learning table and periodically propose
    skills.md updates.
    """
    event = LearningEvent(
        field_key=field_key,
        original_value=original_value,
        edited_value=edited_value,
        action=action,
        form_kind=form_kind,
        tax_year=tax_year,
    )
    # For M1, we just return the event. In M3, we'll persist this.
    return event


__all__ = [
    "FieldEdit",
    "capture_field_edit",
    "is_significant_edit",
    "LearningEvent",
    "record_field_review",
    "ReportEdit",
    "capture_report_edit",
    "propose_skills_update",
    "assert_pii_safe",
]
