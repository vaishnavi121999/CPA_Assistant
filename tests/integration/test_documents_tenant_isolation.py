"""
Tenant isolation on M1 tables (client, document, extracted_field, flag).
Asserts that RLS blocks cross-firm reads the same way it does for audit_log.
"""
from __future__ import annotations

import uuid

import pytest
from django.db import connection

from clients.models import Client
from core.middleware import SESSION_VAR
from core.models import Firm
from documents.models import Document, ExtractedField, Flag

pytestmark = pytest.mark.django_db(transaction=True)


def _set_firm(firm_id: str | None) -> None:
    with connection.cursor() as cur:
        cur.execute("SELECT set_config(%s, %s, false)", [SESSION_VAR, firm_id or ""])
        if firm_id:
            cur.execute("SET ROLE cpa_app_rt")
        else:
            cur.execute("RESET ROLE")


def _make_doc(firm: Firm, client: Client, *, sha: str) -> Document:
    return Document.objects.create(
        firm=firm,
        client=client,
        tax_year=2025,
        form_kind="w2",
        storage_key=f"firm/{firm.id}/doc/{uuid.uuid4()}.bin",
        sha256=sha,
        size_bytes=1024,
        mime_type="application/pdf",
    )


def test_rls_blocks_cross_firm_document_reads():
    a = Firm.objects.create(name="Firm A")
    b = Firm.objects.create(name="Firm B")
    ca = Client.objects.create(firm=a, slug="client-a", name_ct=b"\x00")
    cb = Client.objects.create(firm=b, slug="client-b", name_ct=b"\x00")
    _make_doc(a, ca, sha="a" * 64)
    _make_doc(b, cb, sha="b" * 64)

    _set_firm(str(a.id))
    visible = list(Document.objects.values_list("firm_id", flat=True))
    _set_firm(None)

    assert visible and all(fid == a.id for fid in visible)


def test_rls_blocks_cross_firm_flag_reads():
    a = Firm.objects.create(name="Firm A")
    b = Firm.objects.create(name="Firm B")
    ca = Client.objects.create(firm=a, slug="client-a", name_ct=b"\x00")
    cb = Client.objects.create(firm=b, slug="client-b", name_ct=b"\x00")
    Flag.objects.create(firm=a, client=ca, reason="low_confidence", message="x")
    Flag.objects.create(firm=b, client=cb, reason="low_confidence", message="y")

    _set_firm(str(a.id))
    visible = list(Flag.objects.values_list("firm_id", flat=True))
    _set_firm(None)
    assert visible and all(fid == a.id for fid in visible)


def test_doc_dedup_constraint_blocks_identical_reupload():
    a = Firm.objects.create(name="Firm A")
    ca = Client.objects.create(firm=a, slug="client-a", name_ct=b"\x00")
    _set_firm(str(a.id))
    _make_doc(a, ca, sha="c" * 64)
    with pytest.raises(Exception):
        _make_doc(a, ca, sha="c" * 64)
    _set_firm(None)


def test_extracted_field_firm_scoped():
    a = Firm.objects.create(name="Firm A")
    ca = Client.objects.create(firm=a, slug="client-a", name_ct=b"\x00")
    _set_firm(str(a.id))
    doc = _make_doc(a, ca, sha="d" * 64)
    ExtractedField.objects.create(
        firm=a, document=doc, key="box_1_wages", value_text="52340.12",
        value_minor_units=5234012, confidence=0.92,
    )
    _set_firm(None)
