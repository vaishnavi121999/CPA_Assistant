"""
Schema-guided extraction pipeline: OCR → redact → LLM → detokenize → typed result.

PII never crosses the trust boundary: `core.redaction.redact_for_llm`
tokenizes before `LLMProvider.extract` is called, and `detokenize` runs
inside the boundary before anything is persisted or returned.
"""
from .pipeline import ExtractionResult, extract_document

__all__ = ["ExtractionResult", "extract_document"]
