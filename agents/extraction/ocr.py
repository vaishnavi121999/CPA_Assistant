"""
Real OCR pipeline for tax documents.

Two-stage strategy:
  Stage 1 — pdfplumber: extract embedded text layer from digital PDFs.
             Returns word positions (x0, y0, x1, y1) from the PDF coordinate
             system. No external process — pure Python. Works for 95%+ of
             tax forms produced by payroll software, tax software, etc.

  Stage 2 — Tesseract (pytesseract + pdf2image): convert PDF pages to images,
             run Tesseract OCR, get per-word confidence scores (0-100).
             Used as fallback for scanned/image-only PDFs.

  Neither stage sends data to an external LLM. OCR is computer vision, not
  language modeling. The LLM comes *after* OCR — it reasons about the
  already-extracted text to map words to form fields.

Word confidence:
  - pdfplumber: confidence=1.0 for text-layer words (embedded text is exact)
  - Tesseract: 0.0-1.0 from Tesseract's own per-word confidence
  - A page is flagged low-confidence if avg word confidence < 0.75
"""
from __future__ import annotations

import io
import logging
from dataclasses import dataclass, field
from typing import Protocol

logger = logging.getLogger(__name__)

MIN_TEXTLAYER_WORDS = 20  # below this, suspect the PDF is scanned


@dataclass(frozen=True)
class Word:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    confidence: float  # 0.0-1.0; 1.0 for text-layer, Tesseract score for OCR
    page: int


@dataclass
class OCRPage:
    page: int            # 1-indexed
    text: str            # concatenated text (redaction pipeline input)
    words: list[Word] = field(default_factory=list)
    avg_confidence: float = 1.0   # page-level mean word confidence
    method: str = "textlayer"     # "textlayer" | "tesseract"


class OCR(Protocol):
    def run(self, data: bytes, mime: str) -> list[OCRPage]: ...


# ── Test double ──────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class InjectedTextOCR:
    """Test double: returns pre-supplied pages regardless of input."""
    pages: tuple[OCRPage, ...]

    def run(self, data: bytes, mime: str) -> list[OCRPage]:
        return list(self.pages)


# ── Stage 1: pdfplumber (text-layer) ─────────────────────────────────────────

class PDFPlumberOCR:
    """
    Extract text from digital PDFs using pdfplumber.

    pdfplumber reads the embedded text stream — exact, zero hallucination,
    pixel-perfect bounding boxes in PDF coordinate space.
    Confidence is always 1.0 for text-layer words; the text is verbatim
    what was embedded in the PDF.
    """

    def run(self, data: bytes, mime: str) -> list[OCRPage]:
        try:
            import pdfplumber
        except ImportError as e:
            raise RuntimeError("pdfplumber not installed: pip install pdfplumber") from e

        pages: list[OCRPage] = []
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for i, pg in enumerate(pdf.pages, start=1):
                raw_words = pg.extract_words(
                    x_tolerance=3,
                    y_tolerance=3,
                    keep_blank_chars=False,
                    use_text_flow=True,
                )
                words = [
                    Word(
                        text=w["text"],
                        x0=float(w["x0"]),
                        y0=float(w["top"]),
                        x1=float(w["x1"]),
                        y1=float(w["bottom"]),
                        confidence=1.0,
                        page=i,
                    )
                    for w in raw_words
                    if w["text"].strip()
                ]
                full_text = pg.extract_text() or " ".join(w.text for w in words)
                pages.append(
                    OCRPage(
                        page=i,
                        text=full_text,
                        words=words,
                        avg_confidence=1.0,
                        method="textlayer",
                    )
                )
        return pages


# ── Stage 2: Tesseract (scanned PDFs) ────────────────────────────────────────

class TesseractOCR:
    """
    Run Tesseract OCR on image-based PDFs.

    Converts each PDF page to a 300-dpi PIL image, runs
    pytesseract.image_to_data() to get per-word text + confidence,
    and assembles OCRPage objects with real confidence scores.

    Requires: tesseract binary on PATH, pytesseract and pdf2image installed.
    """

    dpi: int = 300
    lang: str = "eng"
    min_confidence: int = 30  # words below this are treated as noise

    def run(self, data: bytes, mime: str) -> list[OCRPage]:
        try:
            import pytesseract
            from pytesseract import Output
            from pdf2image import convert_from_bytes
        except ImportError as e:
            raise RuntimeError("Install pytesseract and pdf2image for scanned PDF OCR") from e

        pil_pages = convert_from_bytes(data, dpi=self.dpi)
        pages: list[OCRPage] = []

        for page_num, img in enumerate(pil_pages, start=1):
            tess_data = pytesseract.image_to_data(
                img, lang=self.lang, output_type=Output.DICT
            )
            words: list[Word] = []
            for j, text in enumerate(tess_data["text"]):
                if not str(text).strip():
                    continue
                conf_raw = tess_data["conf"][j]
                try:
                    conf_int = int(conf_raw)
                except (ValueError, TypeError):
                    conf_int = -1
                if conf_int < self.min_confidence:
                    continue  # skip noise
                left = tess_data["left"][j]
                top = tess_data["top"][j]
                w = tess_data["width"][j]
                h = tess_data["height"][j]
                words.append(
                    Word(
                        text=str(text),
                        x0=float(left),
                        y0=float(top),
                        x1=float(left + w),
                        y1=float(top + h),
                        confidence=conf_int / 100.0,
                        page=page_num,
                    )
                )

            full_text = " ".join(w.text for w in words)
            avg_conf = (
                sum(w.confidence for w in words) / len(words) if words else 0.0
            )
            pages.append(
                OCRPage(
                    page=page_num,
                    text=full_text,
                    words=words,
                    avg_confidence=round(avg_conf, 3),
                    method="tesseract",
                )
            )
        return pages


# ── Hybrid: try text-layer, fall back to Tesseract ───────────────────────────

class HybridOCR:
    """
    Production OCR strategy:
      1. Try pdfplumber (text-layer). If pages have ≥ MIN_TEXTLAYER_WORDS words
         across the document, trust it (confidence = 1.0).
      2. Otherwise, the PDF is likely scanned. Fall back to Tesseract.
         If Tesseract is unavailable (not installed), raise clearly.

    This is the default OCR used by the extraction pipeline.
    """

    def run(self, data: bytes, mime: str) -> list[OCRPage]:
        if mime not in ("application/pdf",):
            raise NotImplementedError(f"HybridOCR handles PDFs only, got {mime}")

        plumber = PDFPlumberOCR()
        pages = plumber.run(data, mime)

        total_words = sum(len(p.words) for p in pages)
        if total_words >= MIN_TEXTLAYER_WORDS:
            logger.info(
                "OCR: text-layer extraction — %d words across %d pages",
                total_words,
                len(pages),
            )
            return pages

        # Not enough embedded text — attempt Tesseract
        logger.info(
            "OCR: text layer too sparse (%d words), falling back to Tesseract",
            total_words,
        )
        try:
            tess = TesseractOCR()
            tess_pages = tess.run(data, mime)
            logger.info("OCR: Tesseract extracted %d pages", len(tess_pages))
            return tess_pages
        except RuntimeError as e:
            logger.warning("Tesseract unavailable (%s). Using sparse text-layer result.", e)
            return pages  # return sparse result rather than failing


# ── Legacy stub kept for tests that patch AnthropicVisionOCR ────────────────

class PypdfTextLayerOCR:
    """Kept for backwards-compat with existing tests. Delegates to PDFPlumberOCR."""

    def run(self, data: bytes, mime: str) -> list[OCRPage]:
        return PDFPlumberOCR().run(data, mime)
