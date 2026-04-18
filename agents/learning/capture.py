"""
Field edit capture for the learning loop.

This module provides pure functions to capture accountant edits on extracted
fields. The captured data will be used in M3 to propose skills.md updates.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FieldEdit:
    """A captured edit from an accountant's field review."""
    field_key: str
    original_value: str
    edited_value: str | None
    action: "accepted" | "edited" | "rejected"
    form_kind: str
    tax_year: int
    confidence_original: float | None = None


def capture_field_edit(
    field_key: str,
    original_value: str,
    edited_value: str | None,
    action: "accepted" | "edited" | "rejected",
    form_kind: str,
    tax_year: int,
    confidence_original: float | None = None,
) -> FieldEdit:
    """
    Capture a field edit for learning.

    This is a pure function that returns a FieldEdit object. In M1, we
    capture these but don't persist them (persistence lands in M3 with
    the learning table and skills.md proposal flow).

    Args:
        field_key: The schema-defined field key (e.g., "box_1_wages")
        original_value: The extracted value from the document
        edited_value: The accountant's corrected value (if action="edited")
        action: The review action taken by the accountant
        form_kind: The form type (e.g., "w2", "1099_int")
        tax_year: The tax year of the document
        confidence_original: The original extraction confidence (optional)

    Returns:
        A FieldEdit object containing the captured data
    """
    return FieldEdit(
        field_key=field_key,
        original_value=original_value,
        edited_value=edited_value,
        action=action,
        form_kind=form_kind,
        tax_year=tax_year,
        confidence_original=confidence_original,
    )


def is_significant_edit(edit: FieldEdit, threshold: float = 0.1) -> bool:
    """
    Determine if an edit is significant enough to be worth learning from.

    An edit is significant if:
    - The action is "edited" (not just accepted or rejected)
    - The edited value differs meaningfully from the original (simple check)

    In M3, this can be enhanced with semantic diff logic.
    """
    if edit.action != "edited" or not edit.edited_value:
        return False
    if edit.edited_value == edit.original_value:
        return False
    # Simple length-based significance check; can be enhanced in M3
    if abs(len(edit.edited_value) - len(edit.original_value)) / max(len(edit.original_value), 1) > threshold:
        return True
    return True
