"""
Dependency tracking agents.

M2 feature: future dependency prediction and reminder scheduling.
"""
from __future__ import annotations

from .future import suggest_future_dependencies

__all__ = ["suggest_future_dependencies"]
