"""
Audit-log writer. Every read/write of client data goes through here.
Context is validated PII-safe before persistence — a leaked SSN in an
audit row is still a leak.
"""
from __future__ import annotations

from typing import Any

from .models import AuditLog, Firm, User
from .redaction import assert_pii_safe


def record(
    *,
    firm: Firm | None,
    actor: User | None,
    action: str,
    target_type: str,
    target_id: str,
    context: dict[str, Any] | None = None,
) -> AuditLog:
    ctx = context or {}
    for v in ctx.values():
        assert_pii_safe(v)
    assert_pii_safe(target_id)
    return AuditLog.objects.create(
        firm=firm,
        actor=actor,
        action=action,
        target_type=target_type,
        target_id=target_id,
        context=ctx,
    )
