"""Redaction must tokenize PII on the way out and detokenize on the way in."""
import pytest

from core.redaction import assert_pii_safe, detokenize, redact_for_llm


def test_redacts_ssn_ein_email_phone_dob():
    text = (
        "Client Jane Doe, SSN 123-45-6789, EIN 12-3456789, DOB 01/02/1980, "
        "email jane@example.com, phone (555) 123-4567."
    )
    redacted, table = redact_for_llm(text)
    for needle in ["123-45-6789", "12-3456789", "01/02/1980", "jane@example.com", "555"]:
        assert needle not in redacted, f"leaked {needle!r}"
    assert set(table.mapping.values()) >= {"123-45-6789", "12-3456789", "jane@example.com"}


def test_detokenize_roundtrip():
    text = "SSN 000-00-0000 and EIN 99-9999999"
    redacted, table = redact_for_llm(text)
    assert detokenize(redacted, table) == text


def test_tokens_are_fresh_per_call():
    """Same PII in two calls must produce different tokens — no cross-call correlation."""
    r1, t1 = redact_for_llm("SSN 123-45-6789")
    r2, t2 = redact_for_llm("SSN 123-45-6789")
    assert r1 != r2
    assert set(t1.mapping) != set(t2.mapping)


def test_assert_pii_safe_blocks_ssn():
    with pytest.raises(ValueError):
        assert_pii_safe("target=123-45-6789")


def test_assert_pii_safe_passes_opaque_ids():
    # UUIDs, document IDs, hashes — allowed.
    assert_pii_safe("doc_a1b2c3d4")
    assert_pii_safe("firm:7f6a8b2e-9c10-4f2e-b3a1-c2d3e4f5a6b7")
