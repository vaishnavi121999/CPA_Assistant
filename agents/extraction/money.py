"""
Dollar-decimal → integer minor-unit conversion.

Per CLAUDE.md: money is stored as integer minor units, never floats.
LLMs extract; code arithmetic. A dollar string that won't parse cleanly
returns None and triggers a flag upstream — never a silent 0.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

_CLEAN = re.compile(r"[,$\s]")


def to_minor_units(dollars: str) -> int | None:
    """Parse a US-formatted dollar string into integer cents. Returns None on failure."""
    if dollars is None:
        return None
    s = _CLEAN.sub("", dollars.strip())
    if s in ("", "-"):
        return None
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    cents = (d * 100).quantize(Decimal("1"))
    return int(cents)
