"""
Pure-code anomaly / flag detection.

Never an LLM call — arithmetic and threshold checks run deterministically
(CLAUDE.md: LLMs extract, code arithmetic).
"""
from .checks import (
    CandidateFlag,
    check_confidence,
    check_cross_field_w2,
    check_ranges,
    detect_duplicate,
    detect_missing_dependencies,
)

__all__ = [
    "CandidateFlag",
    "check_confidence",
    "check_cross_field_w2",
    "check_ranges",
    "detect_duplicate",
    "detect_missing_dependencies",
]
