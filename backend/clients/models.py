"""
Client + tax-year + prior-return-form inventory.

Minimal surface for M1: documents attach to clients; missing-dependency
detection diffs this year's form inventory against `PriorReturnForm`
rows from prior years.

PII (client name, email, TIN) is stored encrypted-at-rest via AES-GCM
envelope. The `name` column keeps a hash for search/dedupe; the
plaintext lives in `name_ct` (ciphertext). Row-level security on
firm_id is enforced by DB policies (see migration).
"""
from __future__ import annotations

import uuid

from django.db import models

from core.models import TenantModel


class Client(TenantModel):
    """A taxpayer the firm represents."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Opaque reference for logs/UI. Plaintext name is in `name_ct`.
    slug = models.CharField(max_length=32)
    name_ct = models.BinaryField()
    email_ct = models.BinaryField(null=True, blank=True)
    # TIN (SSN/EIN) ciphertext. Decrypt only inside trust boundary.
    tin_ct = models.BinaryField(null=True, blank=True)
    # Non-PII metadata — safe to index / surface in logs.
    entity_type = models.CharField(
        max_length=16,
        choices=[("individual", "individual"), ("business", "business")],
        default="individual",
    )
    # Tax profile metadata — not PII, safe unencrypted.
    filing_status = models.CharField(
        max_length=8,
        choices=[
            ("single", "Single"),
            ("mfj", "Married Filing Jointly"),
            ("mfs", "Married Filing Separately"),
            ("hoh", "Head of Household"),
            ("qss", "Qualifying Surviving Spouse"),
        ],
        blank=True,
        default="",
    )
    state = models.CharField(max_length=2, blank=True, default="")
    # Fiscal year end month (1–12). Individuals are always 12 (Dec 31).
    fiscal_year_end_month = models.PositiveSmallIntegerField(default=12)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "client"
        constraints = [
            models.UniqueConstraint(fields=["firm", "slug"], name="client_firm_slug_uq"),
        ]
        indexes = [models.Index(fields=["firm", "created_at"])]

    def __str__(self) -> str:
        return f"Client<{self.slug}>"


class PriorReturnForm(TenantModel):
    """
    A form that appeared on a prior-year return for this client.
    Used by the missing-dependency detector: anything here whose
    `tax_year == this_year - 1` and has no matching Document this
    year is flagged.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="prior_forms")
    tax_year = models.PositiveSmallIntegerField()
    form_kind = models.CharField(max_length=32)
    # e.g. employer EIN / payer EIN — matching key across years.
    issuer_ref_hash = models.CharField(max_length=64, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "prior_return_form"
        indexes = [
            models.Index(fields=["firm", "client", "tax_year"]),
            models.Index(fields=["firm", "client", "form_kind"]),
        ]
