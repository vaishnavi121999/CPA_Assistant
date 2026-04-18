"""
Tenant isolation must hold even against a crafted ORM query. This test
creates two firms with audit rows, sets the RLS session var, and asserts
that cross-firm reads return zero rows.

Requires a live Postgres (docker-compose up). Skips otherwise.
"""
import uuid

import pytest
from django.db import connection

from core.middleware import SESSION_VAR
from core.models import AuditLog, Firm

pytestmark = pytest.mark.django_db(transaction=True)


def _set_firm(firm_id: str | None) -> None:
    """Scope the connection as the runtime role would — RLS enforced."""
    with connection.cursor() as cur:
        cur.execute("SELECT set_config(%s, %s, false)", [SESSION_VAR, firm_id or ""])
        if firm_id:
            cur.execute("SET ROLE cpa_app_rt")
        else:
            cur.execute("RESET ROLE")


def test_rls_blocks_cross_firm_audit_reads():
    a = Firm.objects.create(name="Firm A")
    b = Firm.objects.create(name="Firm B")
    AuditLog.objects.create(firm=a, action="read", target_type="client", target_id=str(uuid.uuid4()))
    AuditLog.objects.create(firm=b, action="read", target_type="client", target_id=str(uuid.uuid4()))

    _set_firm(str(a.id))
    visible = list(AuditLog.objects.values_list("firm_id", flat=True))
    _set_firm(None)

    assert visible, "expected at least firm A's row"
    assert all(fid == a.id for fid in visible), f"leaked rows from another firm: {visible}"


def test_rls_blocks_cross_firm_insert():
    a = Firm.objects.create(name="Firm A")
    b = Firm.objects.create(name="Firm B")
    _set_firm(str(a.id))
    with pytest.raises(Exception):
        # WITH CHECK clause must reject insert targeting another firm.
        AuditLog.objects.create(firm=b, action="read", target_type="x", target_id="y")
    _set_firm(None)


def test_audit_log_is_append_only():
    a = Firm.objects.create(name="Firm A")
    _set_firm(str(a.id))
    row = AuditLog.objects.create(firm=a, action="read", target_type="x", target_id="y")
    with pytest.raises(Exception):
        AuditLog.objects.filter(pk=row.pk).update(action="update")
    with pytest.raises(Exception):
        AuditLog.objects.filter(pk=row.pk).delete()
    _set_firm(None)
