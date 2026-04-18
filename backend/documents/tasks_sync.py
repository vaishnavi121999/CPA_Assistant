"""
Synchronous extraction runner — called by the Celery task and directly by tests.

Builds the OCR + LLM providers from Django settings and delegates to
documents/tasks.py (run_extraction). Separated from the Celery task wrapper
to keep the pipeline unit-testable without a Celery worker.

JSON documents (mime_type=application/json) are treated as pre-extracted and
skipped — their ExtractedField rows come from the seed script.
"""
from __future__ import annotations

import logging

from django.conf import settings

logger = logging.getLogger(__name__)

# Resolve model alias: "claude-haiku-4.5" → "claude-haiku-4-5-20251001"
_MODEL_ALIASES = {
    "claude-haiku-4.5": "claude-haiku-4-5-20251001",
    "claude-haiku-4-5": "claude-haiku-4-5-20251001",
    "claude-sonnet-4.6": "claude-sonnet-4-6",
    "claude-opus-4.7": "claude-opus-4-7",
}


def _resolve_model(model: str) -> str:
    return _MODEL_ALIASES.get(model, model)


def run_extraction_for_document(document) -> "ExtractionResult":  # type: ignore[name-defined]
    """
    Build OCR + LLM from settings and run the extraction pipeline.

    Skips JSON documents (already pre-extracted by seed script).
    """
    from agents.extraction.ocr import AnthropicVisionOCR, PypdfTextLayerOCR
    from agents.extraction.llm import AnthropicLLM
    from documents.tasks_impl import run_extraction
    from agents.extraction.pipeline import ExtractionResult

    if document.mime_type == "application/json":
        logger.info(
            "Document %s is application/json (pre-extracted seed data) — skipping OCR pipeline.",
            document.id,
        )
        return ExtractionResult(form_kind=document.form_kind, fields=[], ocr_empty=False)

    api_key = settings.ANTHROPIC_API_KEY
    model = _resolve_model(settings.LLM_MODEL)

    if api_key:
        ocr = AnthropicVisionOCR(api_key=api_key, model=model)
        llm = AnthropicLLM(api_key=api_key, model=model)
    else:
        # Dev fallback: text-layer OCR only (works for PDFs with embedded text).
        logger.warning("No ANTHROPIC_API_KEY — using PypdfTextLayerOCR fallback.")
        ocr = PypdfTextLayerOCR()
        from agents.extraction.llm import StubLLM, ExtractedValue
        llm = StubLLM(answers={})

    return run_extraction(document, ocr=ocr, llm=llm)
