"""
Celery task for document extraction pipeline.

Triggered after a document upload. Orchestrates:
  fetch bytes → OCR → redact → LLM extract → anomaly checks → persist

Uses AnthropicVisionOCR (Claude native PDF understanding) and AnthropicLLM
(tool-use structured extraction) — both from settings.ANTHROPIC_API_KEY with
model settings.LLM_MODEL.

JSON documents (application/json, from cpa_demo_data seed) are skipped here
since they are already loaded as ExtractedField rows by the seed script.
"""
from __future__ import annotations

import logging

from celery import shared_task
from django.conf import settings

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def extract_document_task(self, document_id: str) -> dict:
    """
    Async Celery task: run the extraction pipeline for one Document.

    Args:
        document_id: UUID string of the Document to process.

    Returns dict with keys: status, form_kind, field_count (for Celery result backend).
    """
    from documents.models import Document
    from documents.tasks_sync import run_extraction_for_document

    try:
        doc = Document.objects.select_related("firm", "client").get(pk=document_id)
    except Document.DoesNotExist:
        logger.error("extract_document_task: Document %s not found", document_id)
        return {"status": "not_found"}

    if doc.status not in ("uploaded", "failed"):
        logger.info(
            "extract_document_task: Document %s already in status=%s — skipping",
            document_id, doc.status,
        )
        return {"status": doc.status}

    try:
        result = run_extraction_for_document(doc)
        return {
            "status": "ok",
            "form_kind": result.form_kind,
            "field_count": len(result.fields),
            "ocr_empty": result.ocr_empty,
        }
    except Exception as exc:
        logger.error("extract_document_task: Document %s failed: %s", document_id, exc)
        try:
            raise self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            doc.status = "failed"
            doc.failure_reason = str(exc)[:128]
            doc.save(update_fields=["status", "failure_reason"])
            return {"status": "failed", "error": str(exc)[:128]}
