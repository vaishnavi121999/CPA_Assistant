"""
PII redaction + tokenization for LLM traffic.

The ONLY supported path for sending client text to an external model:

    redacted, table = redact_for_llm(text)
    response = call_llm(redacted)
    final = detokenize(response, table)

Tokens are deterministic-per-call (not deterministic-per-value) so a
leaked token table cannot be correlated across requests. Values never
leave the trust boundary. The token table stays in memory; never log it.

Patterns here are intentionally broad — false positives (over-redacting)
are acceptable; false negatives (leaking PII) are not.
"""
from __future__ import annotations

import re
import secrets
from dataclasses import dataclass
from typing import Final

# Order matters — more-specific patterns first.
_PATTERNS: Final[list[tuple[str, re.Pattern[str]]]] = [
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("EIN", re.compile(r"\b\d{2}-\d{7}\b")),
    ("ITIN", re.compile(r"\b9\d{2}-[78]\d-\d{4}\b")),
    # Bank / brokerage account-ish: 8–17 digit runs not at a word boundary
    # that survived more specific patterns above. Conservative on purpose.
    ("ACCT", re.compile(r"\b\d{8,17}\b")),
    ("DOB", re.compile(r"\b(?:0?[1-9]|1[0-2])[/-](?:0?[1-9]|[12]\d|3[01])[/-](?:19|20)\d{2}\b")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("PHONE", re.compile(r"\b(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b")),
]


@dataclass
class TokenTable:
    """Maps synthetic token -> original value. In-memory only; never persist."""

    mapping: dict[str, str]


def redact_for_llm(text: str) -> tuple[str, TokenTable]:
    """Replace PII with opaque tokens. Returns (redacted_text, token_table)."""
    table: dict[str, str] = {}

    def _sub(kind: str) -> callable:
        def repl(match: re.Match[str]) -> str:
            tok = f"<<{kind}_{secrets.token_hex(4)}>>"
            table[tok] = match.group(0)
            return tok

        return repl

    for kind, pat in _PATTERNS:
        text = pat.sub(_sub(kind), text)
    return text, TokenTable(mapping=table)


def detokenize(text: str, table: TokenTable) -> str:
    """Replace tokens with their original values — inside the trust boundary only."""
    for tok, val in table.mapping.items():
        text = text.replace(tok, val)
    return text


def assert_pii_safe(value: object) -> None:
    """
    Defensive check used by loggers and audit writers. Raises if any PII
    pattern matches the stringified value. Intentionally strict: a false
    positive here forces the caller to redact; a false negative leaks PII.
    """
    s = str(value)
    for kind, pat in _PATTERNS:
        if pat.search(s):
            raise ValueError(f"pii_safe assertion failed: matched {kind}")
