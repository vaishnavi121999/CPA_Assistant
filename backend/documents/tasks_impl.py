"""
Core synchronous extraction implementation. Called by tasks_sync.run_extraction_for_document.

Boundary responsibilities:
  - fetch encrypted bytes from MinIO and decrypt inside the boundary
  - choose the schema per document.form_kind
  - run `agents.extraction.pipeline.extract_document` (pure function)
  - run `agents.anomaly` checks against the typed result
  - persist ExtractedField + Flag rows; audit-log every mutation

Idempotent on (firm, client, tax_year, sha256) via the `doc_dedup_uq` constraint.
"""
from __future__ import annotations

from typing import Iterable

from django.db import transaction
from django.utils import timezone

from agents.anomaly import (
    CandidateFlag,
    check_confidence,
    check_cross_field_w2,
    check_ranges,
    detect_duplicate,
    detect_missing_dependencies,
)
from agents.extraction import extract_document
from agents.extraction.llm import LLMProvider
from agents.extraction.ocr import OCR
from agents.extraction.pipeline import ExtractionResult, FieldOutput
from agents.extraction.schemas import schema_for
from clients.models import PriorReturnForm
from core.audit import record as audit
from core.redaction import assert_pii_safe

from .models import Document, ExtractedField, Flag
from .storage import BlobStore, default_store, object_aad


def run_extraction(
    document: Document,
    *,
    ocr: OCR,
    llm: LLMProvider,
    store: BlobStore | None = None,
) -> ExtractionResult:
    """Synchronous entry point used by Celery task and tests."""
    schema = schema_for(document.form_kind)
    if schema is None:
        _fail(document, f"no schema for form_kind={document.form_kind}")
        return ExtractionResult(form_kind=document.form_kind, ocr_empty=True)

    blob_store = store or default_store()
    data = blob_store.get(
        document.storage_key,
        aad=object_aad(str(document.firm_id), str(document.id)),
    )

    document.status = "extracting"
    document.save(update_fields=["status"])

    result = extract_document(data, document.mime_type, schema=schema, ocr=ocr, llm=llm)

    if result.ocr_empty:
        _fail(document, "ocr produced no text")
        return result

    with transaction.atomic():
        _persist_fields(document, result.fields)
        _run_anomaly_checks(document, result.fields)
        document.status = "review_ready"
        document.extracted_at = timezone.now()
        document.save(update_fields=["status", "extracted_at"])
        audit(
            firm=document.firm,
            actor=None,
            action="create",
            target_type="document.extracted",
            target_id=str(document.id),
            context={"form_kind": document.form_kind, "field_count": len(result.fields)},
        )
    return result


def _fail(document: Document, reason: str) -> None:
    assert_pii_safe(reason)
    document.status = "failed"
    document.failure_reason = reason[:128]
    document.save(update_fields=["status", "failure_reason"])


def _persist_fields(document: Document, fields: Iterable[FieldOutput]) -> None:
    for f in fields:
        ExtractedField.objects.update_or_create(
            document=document,
            key=f.key,
            defaults={
                "firm": document.firm,
                "value_text": f.value_text,
                "value_minor_units": f.value_minor_units,
                "confidence": f.confidence,
                "source_page": f.source_page,
            },
        )


def _run_anomaly_checks(document: Document, fields: list[FieldOutput]) -> None:
    candidates: list[CandidateFlag] = []
    candidates += check_confidence(fields)
    candidates += check_ranges(document.form_kind, fields)
    candidates += check_cross_field_w2(fields, tax_year=document.tax_year)

    existing = (
        Document.objects.filter(
            firm=document.firm, client=document.client, tax_year=document.tax_year, sha256=document.sha256
        )
        .exclude(pk=document.pk)
        .values_list("sha256", flat=True)
    )
    candidates += detect_duplicate(sha256=document.sha256, existing_sha256s=existing)

    prior = PriorReturnForm.objects.filter(
        firm=document.firm, client=document.client, tax_year=document.tax_year - 1
    ).values_list("form_kind", "issuer_ref_hash")
    current = Document.objects.filter(
        firm=document.firm, client=document.client, tax_year=document.tax_year
    ).values_list("form_kind", "sha256")
    current_tuples = {(k, "") for k, _ in current}
    prior_tuples = {(k, "") for k, _ in prior}
    candidates += detect_missing_dependencies(
        prior_forms=prior_tuples, current_forms=current_tuples
    )

    field_by_key = {e.key: e for e in document.fields.all()}
    for c in candidates:
        assert_pii_safe(c.message)
        Flag.objects.create(
            firm=document.firm,
            client=document.client,
            document=document,
            field=field_by_key.get(c.field_key) if c.field_key else None,
            reason=c.reason,
            severity=c.severity,
            message=c.message,
        )
