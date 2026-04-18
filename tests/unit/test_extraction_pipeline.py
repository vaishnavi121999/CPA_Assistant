"""
End-to-end extraction pipeline with stub OCR + stub LLM.

Critical invariant verified here: the prompt the LLM sees contains no
raw PII even when the source document does. This is the primary guard
against CLAUDE.md rule 1 violations.
"""
from __future__ import annotations

from agents.extraction.llm import ExtractedValue, StubLLM
from agents.extraction.ocr import InjectedTextOCR, OCRPage
from agents.extraction.pipeline import extract_document
from agents.extraction.schemas import W2


W2_PAGE_TEXT = (
    "Form W-2 Wage and Tax Statement 2025\n"
    "Employee SSN: 123-45-6789\n"
    "Employer EIN: 12-3456789\n"
    "Employer: ACME Industries LLC\n"
    "Box 1 Wages: 52,340.12\n"
    "Box 2 Federal Withheld: 7,810.00\n"
    "Box 3 Social Security Wages: 52,340.12\n"
    "Box 5 Medicare Wages: 52,340.12\n"
)


def _stub_llm() -> StubLLM:
    # Values the model "returns" — tokens are fine; detokenize happens later.
    return StubLLM(
        answers={
            "employer_ein": ExtractedValue(value="12-3456789", confidence=0.95),
            "employer_name": ExtractedValue(value="ACME Industries LLC", confidence=0.95),
            "employee_tin": ExtractedValue(value="123-45-6789", confidence=0.95),
            "box_1_wages": ExtractedValue(value="52340.12", confidence=0.92),
            "box_2_fed_withheld": ExtractedValue(value="7810.00", confidence=0.88),
            "box_3_ss_wages": ExtractedValue(value="52340.12", confidence=0.92),
            "box_4_ss_withheld": ExtractedValue(value="3245.09", confidence=0.70),  # low → flag
            "box_5_medicare_wages": ExtractedValue(value="52340.12", confidence=0.92),
            "box_6_medicare_withheld": ExtractedValue(value="758.93", confidence=0.90),
            "tax_year": ExtractedValue(value="2025", confidence=0.99),
        }
    )


def test_pipeline_produces_typed_fields_with_minor_units():
    ocr = InjectedTextOCR(pages=(OCRPage(page=1, text=W2_PAGE_TEXT),))
    llm = _stub_llm()
    result = extract_document(
        data=b"dummy bytes", mime="application/pdf", schema=W2, ocr=ocr, llm=llm
    )
    assert not result.ocr_empty
    by_key = {f.key: f for f in result.fields}
    # Money fields converted to cents.
    assert by_key["box_1_wages"].value_minor_units == 5234012
    assert by_key["box_6_medicare_withheld"].value_minor_units == 75893
    # Non-money fields carry text only.
    assert by_key["employer_name"].value_minor_units is None


def test_prompt_never_contains_raw_pii():
    """The LLM must see tokens, not SSN / EIN / employer-identifiable data."""
    ocr = InjectedTextOCR(pages=(OCRPage(page=1, text=W2_PAGE_TEXT),))
    llm = _stub_llm()
    extract_document(data=b"x", mime="application/pdf", schema=W2, ocr=ocr, llm=llm)
    prompt = llm.last_prompt
    assert prompt is not None
    # Raw SSN and EIN must not appear verbatim.
    assert "123-45-6789" not in prompt
    assert "12-3456789" not in prompt


def test_detokenize_maps_tokens_back_to_pii():
    """Simulate a model that echoed the SSN token; detokenize must restore it."""
    from agents.extraction.pipeline import extract_document as _ex

    # Capture the tokenized page the pipeline produced, then construct a
    # StubLLM whose answer is the token string — detokenize() must convert
    # it back to the original SSN inside the boundary.
    captured: dict[str, str] = {}

    class CapturingLLM(StubLLM):
        def extract(self, schema, redacted_pages):  # type: ignore[override]
            captured["page"] = redacted_pages[0]
            # Pull the SSN token out of the redacted text.
            import re

            match = re.search(r"<<SSN_[0-9a-f]+>>", redacted_pages[0])
            assert match, "SSN should have been tokenized"
            self.answers = {
                "employee_tin": ExtractedValue(value=match.group(0), confidence=0.99)
            }
            return super().extract(schema, redacted_pages)

    ocr = InjectedTextOCR(pages=(OCRPage(page=1, text=W2_PAGE_TEXT),))
    llm = CapturingLLM(answers={})
    result = _ex(data=b"x", mime="application/pdf", schema=W2, ocr=ocr, llm=llm)
    by_key = {f.key: f for f in result.fields}
    assert by_key["employee_tin"].value_text == "123-45-6789"


def test_empty_ocr_marks_result_failed():
    ocr = InjectedTextOCR(pages=(OCRPage(page=1, text="   \n "),))
    llm = _stub_llm()
    result = extract_document(b"x", "application/pdf", schema=W2, ocr=ocr, llm=llm)
    assert result.ocr_empty
    assert result.fields == []
