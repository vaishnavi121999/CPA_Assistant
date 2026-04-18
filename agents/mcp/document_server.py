"""
CPA Document MCP Server.

A real Model Context Protocol server using the official `mcp` Python SDK.
This runs as a standalone subprocess — NOT as inline Python functions.
The extraction agent connects to it via stdio transport using MCPClient.

Tools exposed:
  extract_document_text(storage_key, firm_id, document_id)
      → Fetches encrypted bytes from MinIO, decrypts, runs HybridOCR,
        returns JSON: {pages: [{page, text, words, avg_confidence, method}]}

  classify_form_type(text_sample)
      → Heuristic classifier: detects W2/1099-NEC/1099-INT/etc from keywords.
        Returns: {form_kind, confidence, signals}

  get_word_regions(storage_key, firm_id, document_id, page)
      → Returns word bounding boxes for a specific page.
        Returns: {page, words: [{text, x0, y0, x1, y1, confidence}]}

  validate_tin_format(tin_string)
      → Validates SSN (XXX-XX-XXXX) or EIN (XX-XXXXXXX) format without
        logging the actual value.
        Returns: {valid, format, reason}

Run with:
  python agents/mcp/document_server.py

or configured in Claude Desktop's mcpServers block.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys

# Ensure backend is on sys.path for Django models
_BACKEND_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "backend")
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

import django
django.setup()

from mcp.server.fastmcp import FastMCP

logger = logging.getLogger(__name__)
mcp = FastMCP("cpa-document-server")


# ── Tool 1: extract_document_text ────────────────────────────────────────────

@mcp.tool()
def extract_document_text(storage_key: str, firm_id: str, document_id: str) -> str:
    """
    Extract text from a tax document stored in MinIO.

    Fetches the encrypted document, decrypts it within the trust boundary,
    runs HybridOCR (pdfplumber for digital PDFs, Tesseract for scanned),
    and returns per-page structured text with word positions and confidence scores.

    Args:
        storage_key: MinIO object key for the document
        firm_id: Firm UUID for decryption AAD
        document_id: Document UUID for decryption AAD

    Returns:
        JSON string with pages array. Each page has:
          - page (int): 1-indexed page number
          - text (str): full page text
          - words (list): [{text, x0, y0, x1, y1, confidence, page}]
          - avg_confidence (float): mean word confidence (1.0 for digital)
          - method (str): "textlayer" or "tesseract"
    """
    from documents.storage import default_store, object_aad

    try:
        store = default_store()
        data = store.get(storage_key, aad=object_aad(firm_id, document_id))
    except Exception as e:
        return json.dumps({"error": f"storage fetch failed: {type(e).__name__}"})

    # Detect MIME from bytes magic header
    mime = "application/pdf" if data[:4] == b"%PDF" else "application/octet-stream"
    if mime != "application/pdf":
        return json.dumps({"error": "only PDF documents are supported for OCR"})

    from agents.extraction.ocr import HybridOCR
    try:
        ocr = HybridOCR()
        pages = ocr.run(data, mime)
    except Exception as e:
        return json.dumps({"error": f"OCR failed: {type(e).__name__}: {e}"})

    result = {
        "page_count": len(pages),
        "pages": [
            {
                "page": p.page,
                "text": p.text,
                "words": [
                    {
                        "text": w.text,
                        "x0": round(w.x0, 2),
                        "y0": round(w.y0, 2),
                        "x1": round(w.x1, 2),
                        "y1": round(w.y1, 2),
                        "confidence": round(w.confidence, 3),
                    }
                    for w in p.words
                ],
                "avg_confidence": p.avg_confidence,
                "method": p.method,
            }
            for p in pages
        ],
    }
    return json.dumps(result)


# ── Tool 2: classify_form_type ───────────────────────────────────────────────

# Keyword signals per form type. Each entry: (form_kind, weight, pattern)
_FORM_SIGNALS: list[tuple[str, float, str]] = [
    ("w2",         1.0, r"\bW-?2\b"),
    ("w2",         0.8, r"Wage[s]?\s+and\s+Tax\s+Statement"),
    ("w2",         0.6, r"\bBox\s+1\b.*wage|wage.*\bBox\s+1\b"),
    ("w2",         0.5, r"employer\s+identification\s+number|employer\s+ein"),
    ("1099_nec",   1.0, r"1099-?NEC\b"),
    ("1099_nec",   0.8, r"Nonemployee\s+Compensation"),
    ("1099_nec",   0.6, r"\bBox\s+1\b.*nonemployee"),
    ("1099_int",   1.0, r"1099-?INT\b"),
    ("1099_int",   0.8, r"Interest\s+Income"),
    ("1099_div",   1.0, r"1099-?DIV\b"),
    ("1099_div",   0.8, r"Dividends?\s+and\s+Distributions?"),
    ("1099_r",     1.0, r"1099-?R\b"),
    ("1099_r",     0.8, r"Pensions?,?\s+Annuities?"),
    ("1099_r",     0.6, r"Retirement\s+(or\s+)?Profit.Sharing"),
    ("1098",       1.0, r"\b1098\b"),
    ("1098",       0.8, r"Mortgage\s+Interest\s+Statement"),
    ("k1",         1.0, r"Schedule\s+K-?1"),
    ("k1",         0.8, r"Partner.s\s+Share\s+of\s+Income"),
    ("k1",         0.7, r"Shareholder.s\s+Share\s+of\s+Income"),
    ("statement",  0.6, r"Account\s+Statement|Bank\s+Statement"),
    ("statement",  0.5, r"Beginning\s+Balance|Ending\s+Balance"),
]


@mcp.tool()
def classify_form_type(text_sample: str) -> str:
    """
    Classify the tax form type from extracted text using keyword signals.

    Uses a weighted keyword matching approach — no LLM needed for form
    classification. The text is typically the first 500 chars of page 1
    where the form header appears.

    Args:
        text_sample: Extracted text to classify (first 1-2 pages is enough)

    Returns:
        JSON: {form_kind, confidence, signals, alternatives}
    """
    scores: dict[str, float] = {}
    matched: dict[str, list[str]] = {}

    for form_kind, weight, pattern in _FORM_SIGNALS:
        if re.search(pattern, text_sample, re.IGNORECASE):
            scores[form_kind] = scores.get(form_kind, 0.0) + weight
            matched.setdefault(form_kind, []).append(pattern)

    if not scores:
        return json.dumps({
            "form_kind": "unknown",
            "confidence": 0.0,
            "signals": [],
            "alternatives": [],
        })

    best = max(scores, key=scores.__getitem__)
    max_score = max(sum(w for _, w, _ in _FORM_SIGNALS if form == best) for form in [best])
    confidence = min(1.0, scores[best] / max(max_score, 1))

    alternatives = [
        {"form_kind": k, "score": round(v, 2)}
        for k, v in sorted(scores.items(), key=lambda x: -x[1])
        if k != best
    ][:3]

    return json.dumps({
        "form_kind": best,
        "confidence": round(confidence, 3),
        "signals": matched.get(best, []),
        "alternatives": alternatives,
    })


# ── Tool 3: get_word_regions ─────────────────────────────────────────────────

@mcp.tool()
def get_word_regions(storage_key: str, firm_id: str, document_id: str, page: int) -> str:
    """
    Get word bounding boxes for a specific page of a document.

    Used by the extraction agent to locate specific fields by region
    (e.g., find the value to the right of the "Box 1 Wages" label).

    Args:
        storage_key: MinIO object key
        firm_id: Firm UUID for AAD
        document_id: Document UUID for AAD
        page: 1-indexed page number

    Returns:
        JSON: {page, words: [{text, x0, y0, x1, y1, confidence}]}
    """
    from documents.storage import default_store, object_aad

    try:
        data = default_store().get(storage_key, aad=object_aad(firm_id, document_id))
    except Exception as e:
        return json.dumps({"error": str(e)})

    from agents.extraction.ocr import PDFPlumberOCR
    try:
        pages = PDFPlumberOCR().run(data, "application/pdf")
    except Exception as e:
        return json.dumps({"error": f"OCR error: {e}"})

    target = next((p for p in pages if p.page == page), None)
    if not target:
        return json.dumps({"error": f"page {page} not found in document"})

    return json.dumps({
        "page": page,
        "method": target.method,
        "avg_confidence": target.avg_confidence,
        "words": [
            {"text": w.text, "x0": w.x0, "y0": w.y0, "x1": w.x1, "y1": w.y1, "confidence": w.confidence}
            for w in target.words
        ],
    })


# ── Tool 4: validate_tin_format ───────────────────────────────────────────────

@mcp.tool()
def validate_tin_format(tin_string: str) -> str:
    """
    Validate that a TIN string matches SSN or EIN format.

    Does NOT log or store the TIN value — only checks format validity.
    SSN: XXX-XX-XXXX  (9 digits, hyphen-separated)
    EIN: XX-XXXXXXX   (9 digits, one hyphen after 2)

    Args:
        tin_string: The extracted TIN/SSN/EIN to validate

    Returns:
        JSON: {valid, format, reason}
    """
    ssn_pattern = re.compile(r"^\d{3}-\d{2}-\d{4}$")
    ein_pattern = re.compile(r"^\d{2}-\d{7}$")
    # Also accept all-digits (9 digits without dashes)
    raw_pattern = re.compile(r"^\d{9}$")

    if ssn_pattern.match(tin_string):
        # Quick sanity: 000-XX, 666-XX, 900-999-XX are invalid SSNs
        area = tin_string[:3]
        invalid_areas = {"000", "666"} | {str(n) for n in range(900, 1000)}
        if area in invalid_areas:
            return json.dumps({"valid": False, "format": "ssn", "reason": f"invalid area number {area}"})
        return json.dumps({"valid": True, "format": "ssn", "reason": "matches SSN format"})

    if ein_pattern.match(tin_string):
        prefix = int(tin_string[:2])
        # EINs starting with 00, 07-09, 17-19, 28-29, 49, 69, 70, 78-79, 89, 96-99 invalid
        invalid_prefixes = {0, 7, 8, 9, 17, 18, 19, 28, 29, 49, 69, 70, 78, 79, 89, 96, 97, 98, 99}
        if prefix in invalid_prefixes:
            return json.dumps({"valid": False, "format": "ein", "reason": f"invalid EIN prefix {tin_string[:2]}"})
        return json.dumps({"valid": True, "format": "ein", "reason": "matches EIN format"})

    if raw_pattern.match(tin_string):
        return json.dumps({"valid": True, "format": "raw_9digit", "reason": "9-digit number without dashes"})

    return json.dumps({
        "valid": False,
        "format": "unknown",
        "reason": f"does not match SSN (XXX-XX-XXXX) or EIN (XX-XXXXXXX) format",
    })


# ── Entrypoint ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    mcp.run()
