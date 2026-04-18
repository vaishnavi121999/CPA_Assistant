"""
Report generation agents for M3.

Handles summary/report generation using templated prompts that consume
only structured DB data (already redacted or detokenized inside boundary).
"""
from __future__ import annotations

from .generation import generate_report

__all__ = ["generate_report"]
