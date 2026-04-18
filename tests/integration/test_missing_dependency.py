"""
Cross-year missing-dependency detection against the DB:
seed prior-year forms, run the check against current-year documents,
verify the expected flag materializes.
"""
from __future__ import annotations

import pytest
from django.db import connection

from agents.anomaly import detect_missing_dependencies
from clients.models import Client, PriorReturnForm
from core.middleware import SESSION_VAR
from core.models import Firm
from documents.models import Document

pytestmark = pytest.mark.django_db(transaction=True)


def _set_firm(firm_id: str | None) -> None:
    with connection.cursor() as cur:
        cur.execute("SELECT set_config(%s, %s, false)", [SESSION_VAR, firm_id or ""])
        if firm_id:
            cur.execute("SET ROLE cpa_app_rt")
        else:
            cur.execute("RESET ROLE")


def test_prior_year_form_with_no_current_year_match_flags_missing():
    firm = Firm.objects.create(name="Firm A")
    client = Client.objects.create(firm=firm, slug="client-1", name_ct=b"\x00")
    _set_firm(str(firm.id))

    # 2024: had W-2 from ACME and 1099-INT from Chase.
    PriorReturnForm.objects.create(
        firm=firm, client=client, tax_year=2024, form_kind="w2", issuer_ref_hash="acme"
    )
    PriorReturnForm.objects.create(
        firm=firm, client=client, tax_year=2024, form_kind="1099_int", issuer_ref_hash="chase"
    )

    # 2025: only W-2 ingested so far.
    Document.objects.create(
        firm=firm, client=client, tax_year=2025, form_kind="w2",
        storage_key="k1", sha256="e" * 64, size_bytes=1, mime_type="application/pdf",
    )

    prior = list(
        PriorReturnForm.objects.filter(firm=firm, client=client, tax_year=2024)
        .values_list("form_kind", "issuer_ref_hash")
    )
    current = [
        (d.form_kind, "")
        for d in Document.objects.filter(firm=firm, client=client, tax_year=2025)
    ]
    # In M1 we match on form_kind only (issuer hash lands in a post-M1 migration).
    prior_kinds = {(k, "") for k, _ in prior}
    flags = detect_missing_dependencies(prior_forms=prior_kinds, current_forms=current)

    _set_firm(None)
    assert len(flags) == 1
    assert flags[0].reason == "missing_dependency"
    assert "1099_int" in flags[0].message
