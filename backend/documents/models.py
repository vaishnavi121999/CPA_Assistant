"""
Document ingest + extraction models.

Flow: client uploads a form → `Document` row + encrypted blob in MinIO →
Celery extraction task produces `ExtractedField` rows (value, confidence,
source region) → anomaly pass produces `Flag` rows → accountant reviews.

Every financial value keeps a pointer back to its source document +
page + bbox so the accountant can verify in one click.
"""
from __future__ import annotations

import uuid

from django.db import models

from core.models import TenantModel
from clients.models import Client


# Form kinds we support for prefill in M1. New kinds require a schema
# in agents/extraction/schemas.py and a range-check in agents/anomaly.
FORM_KIND_CHOICES = [
    ("w2", "W-2"),
    ("1099_nec", "1099-NEC"),
    ("1099_int", "1099-INT"),
    ("1099_div", "1099-DIV"),
    ("1099_b", "1099-B"),
    ("1099_r", "1099-R"),
    ("1098", "1098"),
    ("k1", "K-1"),
    ("statement", "Bank/Brokerage Statement"),
    ("unknown", "Unknown"),
]


class Document(TenantModel):
    """An uploaded source document. Bytes live in MinIO; row has metadata only."""

    STATUS_CHOICES = [
        ("uploaded", "uploaded"),
        ("extracting", "extracting"),
        ("extracted", "extracted"),
        ("review_ready", "review_ready"),
        ("reviewed", "reviewed"),
        ("failed", "failed"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="documents")
    tax_year = models.PositiveSmallIntegerField()
    form_kind = models.CharField(max_length=16, choices=FORM_KIND_CHOICES, default="unknown")
    # MinIO object key — opaque, no PII.
    storage_key = models.CharField(max_length=256)
    sha256 = models.CharField(max_length=64, db_index=True)
    size_bytes = models.PositiveBigIntegerField()
    mime_type = models.CharField(max_length=64)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="uploaded")
    uploaded_at = models.DateTimeField(auto_now_add=True)
    extracted_at = models.DateTimeField(null=True, blank=True)
    # Short failure reason if status=failed; never contains PII / raw text.
    failure_reason = models.CharField(max_length=128, blank=True, default="")

    class Meta:
        db_table = "document"
        constraints = [
            # Idempotent ingest: same bytes + same client + same year cannot
            # be ingested twice (CLAUDE.md guard: no double-charging time).
            models.UniqueConstraint(
                fields=["firm", "client", "tax_year", "sha256"],
                name="doc_dedup_uq",
            ),
        ]
        indexes = [
            models.Index(fields=["firm", "client", "tax_year"]),
            models.Index(fields=["firm", "status"]),
        ]

    def __str__(self) -> str:
        return f"Document<{self.id}:{self.form_kind}>"


class ExtractedField(TenantModel):
    """
    One field extracted from a document. Values are stored as text for
    display and as integer minor-units (cents) when they represent money,
    per the CLAUDE.md currency guard.

    `confidence` is 0.0-1.0. Anything below the firm's threshold gets a
    `Flag(reason="low_confidence")`.

    `source_page` + `source_bbox` let the review UI highlight the exact
    region in the source PDF.
    """

    REVIEW_CHOICES = [
        ("pending", "pending"),
        ("accepted", "accepted"),
        ("edited", "edited"),
        ("rejected", "rejected"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="fields")
    # Field key is schema-defined per form kind, e.g. "box_1_wages".
    key = models.CharField(max_length=64)
    # Raw extracted value as detokenized text (inside trust boundary).
    value_text = models.TextField()
    # Canonical money representation, if applicable. None for non-money.
    value_minor_units = models.BigIntegerField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="USD")
    confidence = models.FloatField()
    source_page = models.PositiveIntegerField(null=True, blank=True)
    # [x0, y0, x1, y1] in page coords, 0-1 normalized. Optional.
    source_bbox = models.JSONField(null=True, blank=True)
    review_status = models.CharField(max_length=16, choices=REVIEW_CHOICES, default="pending")
    # Post-review accountant-provided value (if edited). Never overwrites
    # the original extraction; preserves the source trail.
    edited_value_text = models.TextField(blank=True, default="")
    edited_by = models.ForeignKey(
        "core.User", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "extracted_field"
        constraints = [
            models.UniqueConstraint(fields=["document", "key"], name="ef_doc_key_uq"),
        ]
        indexes = [models.Index(fields=["firm", "document"])]


class Flag(TenantModel):
    """
    Anomaly / review flag raised by `agents.anomaly`.

    Pure-code-produced — never asked of an LLM. The reason enum is
    exhaustive for M1; new reasons require a checker in agents/anomaly.
    """

    REASON_CHOICES = [
        ("low_confidence", "low_confidence"),
        ("range_anomaly", "range_anomaly"),
        ("id_mismatch", "id_mismatch"),
        ("duplicate", "duplicate"),
        ("missing_dependency", "missing_dependency"),
        ("cross_field_mismatch", "cross_field_mismatch"),
    ]

    SEVERITY_CHOICES = [("info", "info"), ("warn", "warn"), ("block", "block")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        Document, on_delete=models.CASCADE, related_name="flags", null=True, blank=True
    )
    # Not every flag attaches to a field (e.g. missing-dependency has no field).
    field = models.ForeignKey(
        ExtractedField, on_delete=models.CASCADE, related_name="flags", null=True, blank=True
    )
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="flags")
    reason = models.CharField(max_length=32, choices=REASON_CHOICES)
    severity = models.CharField(max_length=8, choices=SEVERITY_CHOICES, default="warn")
    # Short human-readable message. Must not contain raw PII — checked by
    # `assert_pii_safe` before save in tasks/extract.py.
    message = models.CharField(max_length=256)
    resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "flag"
        indexes = [
            models.Index(fields=["firm", "client", "resolved"]),
            models.Index(fields=["firm", "reason"]),
        ]
