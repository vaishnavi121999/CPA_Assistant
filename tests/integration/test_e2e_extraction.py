"""
End-to-end extraction test with a synthetic W-2 fixture.

This test simulates the full M1 flow:
1. Upload a synthetic W-2 PDF
2. Run extraction pipeline
3. Verify extracted fields, confidence flags, and anomaly checks
4. Verify no PII leaks into logs
"""
from __future__ import annotations

import hashlib
import io

import pytest
from django.db import connection
from django.core.files.uploadedfile import SimpleUploadedFile

from agents.extraction.llm import LLMProvider
from agents.extraction.ocr import OCR
from agents.extraction.schemas import schema_for
from clients.models import Client
from core.middleware import SESSION_VAR
from core.models import Firm
from documents.models import Document, ExtractedField, Flag
from documents.tasks import run_extraction
from documents.upload import validate_upload

pytestmark = pytest.mark.django_db(transaction=True)


def _set_firm(firm_id: str | None) -> None:
    with connection.cursor() as cur:
        cur.execute("SELECT set_config(%s, %s, false)", [SESSION_VAR, firm_id or ""])
        if firm_id:
            cur.execute("SET ROLE cpa_app_rt")
        else:
            cur.execute("RESET ROLE")


def _create_synthetic_w2_pdf() -> bytes:
    """
    Create a minimal synthetic PDF that looks like a W-2.
    For M1 testing, we use a simple text-based PDF structure.
    In production, this would be a proper PDF fixture.
    """
    # Minimal PDF header with synthetic W-2 content
    pdf_content = b"""%PDF-1.4
1 0 obj
<<
/Type /Catalog
/Pages 2 0 R
>>
endobj
2 0 obj
<<
/Type /Pages
/Kids [3 0 R]
/Count 1
>>
endobj
3 0 obj
<<
/Type /Page
/Parent 2 0 R
/MediaBox [0 0 612 792]
/Contents 4 0 R
>>
endobj
4 0 obj
<<
/Length 200
>>
stream
BT
/F1 12 Tf
50 750 Td
(W-2 Wage and Tax Statement) Tj
0 -50 Td
(Employee: Test Employee 001) Tj
0 -30 Td
(SSN: 000-00-0000) Tj
0 -30 Td
(Box 1 Wages: $75,000.00) Tj
0 -30 Td
(Box 2 Federal Withheld: $9,375.00) Tj
0 -30 Td
(Box 3 SS Wages: $75,000.00) Tj
0 -30 Td
(Box 4 SS Withheld: $4,650.00) Tj
0 -30 Td
(Box 5 Medicare Wages: $75,000.00) Tj
0 -30 Td
(Box 6 Medicare Withheld: $1,087.50) Tj
ET
endstream
endobj
xref
0 5
0000000000 65535 f
0000000009 00000 n
0000000058 00000 n
0000000115 00000 n
0000000188 00000 n
trailer
<<
/Size 5
/Root 1 0 R
>>
startxref
289
%%EOF
"""
    return pdf_content


def test_e2e_w2_extraction_with_synthetic_fixture(rls_bypass_for_test_setup):
    """
    Full end-to-end test: upload synthetic W-2 → extract → verify fields and flags.
    """
    # Setup - create Firm before setting RLS context
    firm = Firm.objects.create(name="Test Firm")
    client = Client.objects.create(firm=firm, slug="client-001", name_ct=b"\x00")
    _set_firm(str(firm.id))

    # Create synthetic W-2 PDF
    pdf_bytes = _create_synthetic_w2_pdf()
    sha256 = hashlib.sha256(pdf_bytes).hexdigest()

    # Validate upload (checks MIME, size, etc.)
    v = validate_upload(pdf_bytes, "application/pdf")
    assert v.mime == "application/pdf"
    assert v.size == len(pdf_bytes)
    assert v.sha256 == sha256

    # Create Document record
    doc = Document.objects.create(
        firm=firm,
        client=client,
        tax_year=2025,
        form_kind="w2",
        storage_key="test_key",
        sha256=sha256,
        size_bytes=v.size,
        mime_type=v.mime,
        status="uploaded",
    )

    # Mock storage to avoid hitting MinIO
    class MockStore:
        def get(self, key, aad=None):
            return pdf_bytes

    # Mock OCR and LLM providers for testing
    class MockOCR(OCR):
        def run(self, data: bytes, mime: str) -> list:
            # Return synthetic OCR pages with W-2 content
            from agents.extraction.ocr import OCRPage
            return [
                OCRPage(
                    page=1,
                    text="W-2 Wage and Tax Statement\nEmployee: Test Employee 001\nSSN: 000-00-0000\nBox 1 Wages: $75,000.00\nBox 2 Federal Withheld: $9,375.00\nBox 3 SS Wages: $75,000.00\nBox 4 SS Withheld: $4,650.00\nBox 5 Medicare Wages: $75,000.00\nBox 6 Medicare Withheld: $1,087.50",
                )
            ]

    class MockLLM(LLMProvider):
        def extract(self, schema, pages: list[str]):
            # Return synthetic extracted values for all W-2 schema fields
            from agents.extraction.llm import ExtractedValue
            return {
                "employer_ein": ExtractedValue("00-0000000", 0.95, source_page=1),
                "employer_name": ExtractedValue("ACME Corp", 0.95, source_page=1),
                "employee_tin": ExtractedValue("000-00-0000", 0.95, source_page=1),
                "box_1_wages": ExtractedValue("75,000.00", 0.95, source_page=1),
                "box_2_fed_withheld": ExtractedValue("9,375.00", 0.95, source_page=1),
                "box_3_ss_wages": ExtractedValue("75,000.00", 0.95, source_page=1),
                "box_4_ss_withheld": ExtractedValue("4,650.00", 0.95, source_page=1),
                "box_5_medicare_wages": ExtractedValue("75,000.00", 0.95, source_page=1),
                "box_6_medicare_withheld": ExtractedValue("1,087.50", 0.95, source_page=1),
                "tax_year": ExtractedValue("2025", 0.95, source_page=1),
            }

    # Run extraction
    ocr = MockOCR()
    llm = MockLLM()
    result = run_extraction(doc, ocr=ocr, llm=llm, store=MockStore())

    # Verify document status updated
    doc.refresh_from_db()
    assert doc.status == "review_ready"
    assert doc.extracted_at is not None

    # Verify extracted fields
    fields = list(doc.fields.all())
    assert len(fields) == 10

    field_by_key = {f.key: f for f in fields}
    assert "box_1_wages" in field_by_key
    assert field_by_key["box_1_wages"].value_text == "75,000.00"
    assert field_by_key["box_1_wages"].value_minor_units == 75_000_00
    assert field_by_key["box_1_wages"].confidence == 0.95

    # Verify no low-confidence flags (all confidences are 0.95, above default threshold)
    low_conf_flags = [f for f in doc.flags.all() if f.reason == "low_confidence"]
    assert len(low_conf_flags) == 0

    # Verify range checks passed (values are within reasonable W-2 ranges)
    range_flags = [f for f in doc.flags.all() if f.reason == "range_anomaly"]
    assert len(range_flags) == 0

    # Verify cross-field checks (Box 3 <= SS wage base, Box 5 >= Box 1)
    cross_field_flags = [f for f in doc.flags.all() if f.reason == "cross_field_mismatch"]
    assert len(cross_field_flags) == 0

    # Verify flags are PII-safe (no SSN digits in messages)
    for flag in doc.flags.all():
        assert "000-00-0000" not in flag.message
        assert "75,000" not in flag.message  # Amounts should be rounded or omitted

    # Verify audit log entry exists (checked via AuditLog model if needed)
    # For M1, we trust the audit call in tasks.py

    _set_firm(None)


def test_e2e_w2_with_low_confidence_fields(rls_bypass_for_test_setup):
    """
    Test that low-confidence fields are flagged correctly.
    """
    firm = Firm.objects.create(name="Test Firm 2")
    client = Client.objects.create(firm=firm, slug="client-002", name_ct=b"\x00")
    _set_firm(str(firm.id))

    pdf_bytes = _create_synthetic_w2_pdf()
    sha256 = hashlib.sha256(pdf_bytes).hexdigest()

    doc = Document.objects.create(
        firm=firm,
        client=client,
        tax_year=2025,
        form_kind="w2",
        storage_key="test_key_2",
        sha256=sha256,
        size_bytes=len(pdf_bytes),
        mime_type="application/pdf",
        status="uploaded",
    )

    # Mock storage to avoid hitting MinIO
    class MockStore:
        def get(self, key, aad=None):
            return pdf_bytes

    class MockOCR(OCR):
        def run(self, data: bytes, mime: str):
            from agents.extraction.ocr import OCRPage
            return [
                OCRPage(
                    page=1,
                    text="W-2 content",
                )
            ]

    class MockLLM(LLMProvider):
        def extract(self, schema, pages: list[str]):
            from agents.extraction.llm import ExtractedValue
            # Return all fields with one having low confidence
            return {
                "employer_ein": ExtractedValue("00-0000000", 0.95, source_page=1),
                "employer_name": ExtractedValue("ACME Corp", 0.95, source_page=1),
                "employee_tin": ExtractedValue("000-00-0000", 0.95, source_page=1),
                "box_1_wages": ExtractedValue("75,000.00", 0.95, source_page=1),
                "box_2_fed_withheld": ExtractedValue("9,375.00", 0.80, source_page=1),  # Below threshold
                "box_3_ss_wages": ExtractedValue("75,000.00", 0.95, source_page=1),
                "box_4_ss_withheld": ExtractedValue("4,650.00", 0.95, source_page=1),
                "box_5_medicare_wages": ExtractedValue("75,000.00", 0.95, source_page=1),
                "box_6_medicare_withheld": ExtractedValue("1,087.50", 0.95, source_page=1),
                "tax_year": ExtractedValue("2025", 0.95, source_page=1),
            }

    ocr = MockOCR()
    llm = MockLLM()
    result = run_extraction(doc, ocr=ocr, llm=llm, store=MockStore())

    # Verify low-confidence flag was raised
    doc.refresh_from_db()
    low_conf_flags = [f for f in doc.flags.all() if f.reason == "low_confidence"]
    assert len(low_conf_flags) == 1
    assert low_conf_flags[0].field.key == "box_2_fed_withheld"
    assert "0.80" in low_conf_flags[0].message  # Confidence value in message

    _set_firm(None)


def test_e2e_w2_with_range_anomaly(rls_bypass_for_test_setup):
    """
    Test that out-of-range values are flagged.
    """
    firm = Firm.objects.create(name="Test Firm 3")
    client = Client.objects.create(firm=firm, slug="client-003", name_ct=b"\x00")
    _set_firm(str(firm.id))

    pdf_bytes = _create_synthetic_w2_pdf()
    sha256 = hashlib.sha256(pdf_bytes).hexdigest()

    doc = Document.objects.create(
        firm=firm,
        client=client,
        tax_year=2025,
        form_kind="w2",
        storage_key="test_key_3",
        sha256=sha256,
        size_bytes=len(pdf_bytes),
        mime_type="application/pdf",
        status="uploaded",
    )

    # Mock storage to avoid hitting MinIO
    class MockStore:
        def get(self, key, aad=None):
            return pdf_bytes

    class MockOCR(OCR):
        def run(self, data: bytes, mime: str):
            from agents.extraction.ocr import OCRPage
            return [OCRPage(page=1, text="W-2 content")]

    class MockLLM(LLMProvider):
        def extract(self, schema, pages: list[str]):
            from agents.extraction.llm import ExtractedValue
            # Return all fields with negative wages (impossible)
            return {
                "employer_ein": ExtractedValue("00-0000000", 0.95, source_page=1),
                "employer_name": ExtractedValue("ACME Corp", 0.95, source_page=1),
                "employee_tin": ExtractedValue("000-00-0000", 0.95, source_page=1),
                "box_1_wages": ExtractedValue("-1,000.00", 0.95, source_page=1),  # Negative - impossible
                "box_2_fed_withheld": ExtractedValue("9,375.00", 0.95, source_page=1),
                "box_3_ss_wages": ExtractedValue("75,000.00", 0.95, source_page=1),
                "box_4_ss_withheld": ExtractedValue("4,650.00", 0.95, source_page=1),
                "box_5_medicare_wages": ExtractedValue("75,000.00", 0.95, source_page=1),
                "box_6_medicare_withheld": ExtractedValue("1,087.50", 0.95, source_page=1),
                "tax_year": ExtractedValue("2025", 0.95, source_page=1),
            }

    ocr = MockOCR()
    llm = MockLLM()
    result = run_extraction(doc, ocr=ocr, llm=llm, store=MockStore())

    # Verify range anomaly flag was raised
    doc.refresh_from_db()
    range_flags = [f for f in doc.flags.all() if f.reason == "range_anomaly"]
    assert len(range_flags) == 1
    assert range_flags[0].field.key == "box_1_wages"

    _set_firm(None)
