"""
LLM provider interface for schema-guided extraction.

Hard invariant: the prompt reaching `extract()` has already been passed
through `core.redaction.redact_for_llm` — tokens, no raw PII. The
provider enforces this defensively: if it sees an un-redacted PII
pattern, it raises rather than send the request. Belt-and-suspenders per
CLAUDE.md rule 1/9.

AnthropicLLM implements the MCP tool-use pattern: the extraction schema is
expressed as a tool definition, and Claude is forced to call the tool to
return structured extraction results. This gives us typed, validated output
with confidence scores per field rather than free-form JSON parsing.

A2A flow: the ExtractionAgent (this module) is downstream of OCR and
upstream of the AnomalyAgent — it receives redacted page text and returns
ExtractedValue dicts that the Celery task forwards to anomaly checks.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field as dc_field
from typing import Any, Protocol

from core.redaction import assert_pii_safe

from .schemas import FormSchema

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ExtractedValue:
    value: str | None  # raw text as returned by the model (still tokenized)
    confidence: float  # 0.0-1.0; model's stated confidence
    source_page: int | None = None


class LLMProvider(Protocol):
    def extract(self, schema: FormSchema, redacted_pages: list[str]) -> dict[str, ExtractedValue]: ...


# ---------------------------------------------------------------------------
# Prompt builder
# ---------------------------------------------------------------------------

def build_prompt(schema: FormSchema, redacted_pages: list[str]) -> str:
    """Compose the extraction prompt. Verified PII-safe before return."""
    pages_block = "\n\n".join(
        f"--- PAGE {i + 1} ---\n{p}" for i, p in enumerate(redacted_pages)
    )
    wanted = "\n".join(
        f"  key={f.key!r}  →  {f.label}" + (" [money: decimal string]" if f.is_money else "")
        for f in schema.fields
    )
    prompt = (
        f"{schema.prompt_instructions}\n\n"
        "Use the extract tool. Include ALL fields listed below — for fields not found set value=null and confidence=0.0.\n"
        "Money fields: decimal string without $ symbol (e.g. \"52340.12\").\n"
        "Identifiers like SSN/EIN may appear as REDACTED tokens — still extract the token as the value.\n\n"
        f"Fields to extract:\n{wanted}\n\n"
        f"Document text (may span multiple pages):\n{pages_block}"
    )
    assert_pii_safe(prompt)
    return prompt


def parse_response(schema: FormSchema, raw: str) -> dict[str, ExtractedValue]:
    """Parse model JSON into typed results; missing keys become 0-confidence nulls."""
    try:
        obj: Any = json.loads(raw)
    except json.JSONDecodeError:
        obj = {}
    result: dict[str, ExtractedValue] = {}
    for f in schema.fields:
        entry = obj.get(f.key) if isinstance(obj, dict) else None
        if not isinstance(entry, dict):
            result[f.key] = ExtractedValue(value=None, confidence=0.0)
            continue
        value = entry.get("value")
        value_s = None if value is None else str(value)
        conf = entry.get("confidence", 0.0)
        try:
            conf_f = max(0.0, min(1.0, float(conf)))
        except (TypeError, ValueError):
            conf_f = 0.0
        page = entry.get("source_page")
        page_i = int(page) if isinstance(page, int) else None
        result[f.key] = ExtractedValue(value=value_s, confidence=conf_f, source_page=page_i)
    return result


# ---------------------------------------------------------------------------
# Anthropic LLM provider (MCP tool-use pattern)
# ---------------------------------------------------------------------------

def _build_extraction_tool(schema: FormSchema) -> dict:
    """
    Build a Claude tool definition from a FormSchema using an array schema.

    Array approach: Claude returns only fields it actually found, with per-item
    confidence scores. Avoids the nested required-object problem where Claude
    returns null at the top level instead of {value: null, confidence: 0.0}.
    """
    field_list = "\n".join(
        f"  - {f.key}: {f.label}" + (" (money amount)" if f.is_money else "")
        for f in schema.fields
    )
    return {
        "name": f"extract_{schema.form_kind}_fields",
        "description": (
            f"Extract structured fields from a {schema.form_kind.upper()} tax document. "
            f"Fields to extract:\n{field_list}\n\n"
            "Include every field you can find. For fields not present, still include them "
            "with value null and confidence 0.0. Money amounts: decimal string without $ symbol."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "fields": {
                    "type": "array",
                    "description": "All extracted fields from the document",
                    "items": {
                        "type": "object",
                        "properties": {
                            "key": {
                                "type": "string",
                                "description": "Field key exactly as listed above",
                            },
                            "value": {
                                "type": "string",
                                "description": "Extracted value as string, or null if not found",
                            },
                            "confidence": {
                                "type": "number",
                                "description": "Confidence score 0.0-1.0",
                                "minimum": 0.0,
                                "maximum": 1.0,
                            },
                            "source_page": {
                                "type": "integer",
                                "description": "1-indexed page number where value was found",
                            },
                        },
                        "required": ["key", "confidence"],
                    },
                }
            },
            "required": ["fields"],
        },
    }


@dataclass
class AnthropicLLM:
    """
    Production LLM provider. Uses Claude Haiku 4.5 with tool_use (MCP pattern)
    for schema-guided, structured extraction from redacted tax document text.

    The tool definition IS the schema — Claude is constrained to produce exactly
    the fields we need with per-field confidence scores. No free-form JSON parsing.

    PII safety: input must already be redacted (tokens only). `assert_pii_safe`
    is called on the prompt before every API call.
    """

    api_key: str
    model: str = "claude-haiku-4-5-20251001"
    max_tokens: int = 2048

    def extract(self, schema: FormSchema, redacted_pages: list[str]) -> dict[str, ExtractedValue]:
        import anthropic

        prompt = build_prompt(schema, redacted_pages)
        # assert_pii_safe already called in build_prompt — defensive double-check.
        assert_pii_safe(prompt)

        tool_def = _build_extraction_tool(schema)
        client = anthropic.Anthropic(api_key=self.api_key)

        try:
            response = client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                tools=[tool_def],
                tool_choice={"type": "any"},
                messages=[{"role": "user", "content": prompt}],
            )
        except Exception as e:
            logger.error("AnthropicLLM extraction failed: %s", type(e).__name__)
            return {f.key: ExtractedValue(None, 0.0) for f in schema.fields}

        # Find the tool_use block in the response.
        tool_input: dict[str, Any] = {}
        for block in response.content:
            if block.type == "tool_use":
                tool_input = block.input or {}
                break

        if not tool_input:
            logger.warning("AnthropicLLM: no tool_use block in response for %s", schema.form_kind)
            return {f.key: ExtractedValue(None, 0.0) for f in schema.fields}

        return _parse_tool_output(schema, tool_input)


def _parse_tool_output(schema: FormSchema, tool_input: dict[str, Any]) -> dict[str, ExtractedValue]:
    """Parse array-format tool response into ExtractedValue dict keyed by field key."""
    # Start with null defaults for all fields.
    result: dict[str, ExtractedValue] = {f.key: ExtractedValue(None, 0.0) for f in schema.fields}
    valid_keys = {f.key for f in schema.fields}

    items = tool_input.get("fields", [])
    if not isinstance(items, list):
        logger.warning("_parse_tool_output: 'fields' is not a list, got %s", type(items).__name__)
        return result

    for item in items:
        if not isinstance(item, dict):
            continue
        key = item.get("key")
        if key not in valid_keys:
            continue
        raw_val = item.get("value")
        value_s = None if raw_val is None else str(raw_val).strip() or None
        conf = item.get("confidence", 0.0)
        try:
            conf_f = max(0.0, min(1.0, float(conf)))
        except (TypeError, ValueError):
            conf_f = 0.0
        page = item.get("source_page")
        page_i = int(page) if isinstance(page, (int, float)) else None
        result[key] = ExtractedValue(value=value_s, confidence=conf_f, source_page=page_i)

    return result


# ---------------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------------

@dataclass
class StubLLM:
    """Test double. Maps {field_key: ExtractedValue} directly — no network call."""

    answers: dict[str, ExtractedValue]
    last_prompt: str | None = None

    def extract(self, schema: FormSchema, redacted_pages: list[str]) -> dict[str, ExtractedValue]:
        prompt = build_prompt(schema, redacted_pages)
        self.last_prompt = prompt
        return {k: self.answers.get(k, ExtractedValue(None, 0.0)) for k in schema.field_keys()}
