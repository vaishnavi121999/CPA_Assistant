"""
End-to-end extraction pipeline, boundary-safe.

  bytes → OCR → redact → LLM(schema) → detokenize → typed fields

Pure function: no DB writes, no MinIO reads. The Celery task is
responsible for fetching the blob, passing bytes in, and persisting
the returned `ExtractionResult`. This keeps the pipeline unit-testable
without Django or external services.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.redaction import detokenize, redact_for_llm

from .llm import ExtractedValue, LLMProvider
from .money import to_minor_units
from .ocr import OCR, OCRPage
from .schemas import FormSchema


@dataclass
class FieldOutput:
    key: str
    value_text: str  # detokenized inside the boundary
    value_minor_units: int | None
    confidence: float
    source_page: int | None


@dataclass
class ExtractionResult:
    form_kind: str
    fields: list[FieldOutput] = field(default_factory=list)
    # Set when OCR produced nothing parseable — upstream turns this into
    # a `failed` Document row rather than silently producing empty fields.
    ocr_empty: bool = False


def extract_document(
    data: bytes,
    mime: str,
    *,
    schema: FormSchema,
    ocr: OCR,
    llm: LLMProvider,
) -> ExtractionResult:
    pages: list[OCRPage] = ocr.run(data, mime)
    if not pages or all(not p.text.strip() for p in pages):
        return ExtractionResult(form_kind=schema.form_kind, ocr_empty=True)

    # Redact each page independently so the token table scope is per-request.
    redacted_pages: list[str] = []
    combined_table: dict[str, str] = {}
    for p in pages:
        red, table = redact_for_llm(p.text)
        redacted_pages.append(red)
        combined_table.update(table.mapping)

    # LLM sees tokens only. assert_pii_safe inside build_prompt is the guard.
    raw: dict[str, ExtractedValue] = llm.extract(schema, redacted_pages)

    money_keys = schema.money_keys()
    from core.redaction import TokenTable  # local import to keep pipeline dep-light

    table_obj = TokenTable(mapping=combined_table)

    out: list[FieldOutput] = []
    for f_spec in schema.fields:
        ev = raw.get(f_spec.key, ExtractedValue(None, 0.0))
        # Detokenize inside the trust boundary.
        value_text = "" if ev.value is None else detokenize(ev.value, table_obj)
        minor = to_minor_units(value_text) if f_spec.key in money_keys and value_text else None
        out.append(
            FieldOutput(
                key=f_spec.key,
                value_text=value_text,
                value_minor_units=minor,
                confidence=ev.confidence,
                source_page=ev.source_page,
            )
        )
    return ExtractionResult(form_kind=schema.form_kind, fields=out)
