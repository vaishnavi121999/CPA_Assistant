"""
Seed from cpa_demo_data JSON files.

Loads Hartwell Brenner LLP's data directly from mock_data/cpa_demo_data/:
  - clients.json       → Client records
  - staff.json         → User records
  - document_receipt_history.json → Document records
  - tax_forms/*.json   → ExtractedField records (pre-extracted historical data)
  - W2_XL_input_clean_1000.pdf → one raw Document uploaded to MinIO for OCR demo

Run:
  python backend/scripts/seed_from_demo_data.py

Does NOT generate PDFs, does NOT use pdf_builder. JSON is the source of truth.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import uuid
from pathlib import Path

import django

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
django.setup()

from core.encryption import encrypt_str
from core.models import AuditLog, Firm, User
from clients.models import Client
from documents.models import Document, ExtractedField
from documents.storage import default_store, object_aad, object_key

DEMO_DIR = Path(__file__).resolve().parent.parent.parent / "mock_data" / "cpa_demo_data"

# ── entity type mapping ────────────────────────────────────────────────────
ENTITY_MAP: dict[str, str] = {
    "Individual HNW": "individual",
    "Expat Individual": "individual",
    "Sole Proprietor": "individual",
    "Trust / Estate": "individual",
    "S-Corporation": "business",
    "Partnership / LLC": "business",
    "Single-Member LLC": "business",
    "C-Corporation": "business",
    "Non-Profit": "business",
}

# ── document_type → form_kind ──────────────────────────────────────────────
DOC_TYPE_MAP: dict[str, str] = {
    "W-2": "w2",
    "Executive W-2": "w2",
    "W-2 (Owner/Shareholder)": "w2",
    "1099-NEC Received": "1099_nec",
    "1099-INT": "1099_int",
    "1099-DIV": "1099_div",
    "1099-B": "1099_b",
    "1099-R": "1099_r",
    "1099-K Received": "1099_b",  # closest bucket
    "1099-MISC": "1099_nec",
    "1099s Issued": "1099_nec",
    "1098 Mortgage Interest": "1098",
    "Business Bank Statements": "statement",
    "Personal Bank Statements": "statement",
    "Brokerage Statements": "statement",
    "K-1 Received": "k1",
    "K-1 Issued": "k1",
}


# ── helpers ────────────────────────────────────────────────────────────────

def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _upload_bytes(firm: Firm, doc_id: uuid.UUID, data: bytes) -> str:
    key = object_key(str(firm.id), str(doc_id))
    aad = object_aad(str(firm.id), str(doc_id))
    default_store().put(key, data, aad=aad)
    return key


def _to_minor_units(val: float | None) -> int | None:
    if val is None:
        return None
    return round(val * 100)


# ── clear ──────────────────────────────────────────────────────────────────

def clear_all() -> None:
    from documents.models import Flag
    from reports.models import ReportDraft, ReportVersion, SkillsDoc
    from dependencies.models import Dependency, Reminder, ReminderSchedule, TimeEntry
    from emails.models import EmailLog

    ExtractedField.objects.all().delete()
    Flag.objects.all().delete()
    Document.objects.all().delete()
    ReportVersion.objects.all().delete()
    ReportDraft.objects.all().delete()
    SkillsDoc.objects.all().delete()
    TimeEntry.objects.all().delete()
    EmailLog.objects.all().delete()
    Reminder.objects.all().delete()
    ReminderSchedule.objects.all().delete()
    Dependency.objects.all().delete()
    AuditLog.objects.all().delete()
    Client.objects.all().delete()
    User.objects.all().delete()
    Firm.objects.all().delete()
    print("  Cleared all existing data.")


# ── firm + staff ───────────────────────────────────────────────────────────

def seed_firm_and_staff() -> tuple[Firm, dict[str, User]]:
    firm = Firm.objects.create(name="Hartwell Brenner LLP")

    staff_data: list[dict] = json.loads((DEMO_DIR / "staff.json").read_text())
    staff_map: dict[str, User] = {}

    for s in staff_data:
        email = s["email"]
        role = s["role"].lower()
        is_partner = "partner" in role or "managing" in role
        username = s["staff_id"].lower() + "_" + firm.id.hex[:6]
        user = User.objects.create_user(
            email=email,
            username=username,
            password="HartwellDev123!",
            firm=firm,
        )
        staff_map[s["staff_id"]] = user

    print(f"  Firm: {firm.name}")
    print(f"  Users: {len(staff_map)} staff loaded")
    return firm, staff_map


# ── clients ────────────────────────────────────────────────────────────────

def seed_clients(firm: Firm) -> dict[str, Client]:
    clients_data: list[dict] = json.loads((DEMO_DIR / "clients.json").read_text())
    client_map: dict[str, Client] = {}

    # FYE month from "12/31" → 12
    def _fye_month(fye: str) -> int:
        try:
            return int(fye.split("/")[0])
        except Exception:
            return 12

    for c in clients_data:
        slug = c["client_id"].lower()  # c0001, c0002 …
        entity_type = ENTITY_MAP.get(c["entity_type"], "business")

        aad_bytes = slug.encode()
        client = Client.objects.create(
            firm=firm,
            slug=slug,
            name_ct=encrypt_str(c["name"], aad=aad_bytes),
            email_ct=encrypt_str(c.get("email", ""), aad=aad_bytes) if c.get("email") else None,
            tin_ct=encrypt_str(c.get("ein", ""), aad=aad_bytes) if c.get("ein") else None,
            entity_type=entity_type,
            state=c.get("state", "")[:2],
            fiscal_year_end_month=_fye_month(c.get("fye", "12/31")),
        )
        client_map[c["client_id"]] = client

    print(f"  Clients: {len(client_map)} loaded")
    return client_map


# ── documents from receipt history ────────────────────────────────────────

def seed_documents(firm: Firm, client_map: dict[str, Client]) -> dict[str, Document]:
    """
    Create Document records from document_receipt_history.json.
    For receipts with linked tax form JSON files, also load ExtractedFields.
    """
    receipts: list[dict] = json.loads((DEMO_DIR / "document_receipt_history.json").read_text())

    # Build lookup: tax_form_file → parsed JSON data
    tax_form_cache: dict[str, dict | list] = {}

    doc_map: dict[str, Document] = {}  # receipt_id → Document
    created_docs = 0
    created_fields = 0
    skipped = 0

    for receipt in receipts:
        client_id = receipt["client_id"]
        client = client_map.get(client_id)
        if client is None:
            skipped += 1
            continue

        doc_type = receipt.get("document_type", "")
        form_kind = DOC_TYPE_MAP.get(doc_type, "unknown")
        tax_year = receipt.get("tax_year", 2023)

        # Content: use the first linked tax form JSON as canonical bytes.
        # If no linked file, store a minimal JSON placeholder.
        linked: list[str] = receipt.get("linked_tax_form_files", [])
        if linked:
            json_path = DEMO_DIR / linked[0]
            if json_path.exists():
                content = json_path.read_bytes()
                mime = "application/json"
            else:
                content = json.dumps(receipt).encode()
                mime = "application/json"
        else:
            content = json.dumps({"receipt_id": receipt["receipt_id"], "document_type": doc_type}).encode()
            mime = "application/json"

        sha = _sha(content)
        doc_id = uuid.uuid4()

        # Skip duplicate (same client + year + sha256 + form_kind).
        if Document.objects.filter(firm=firm, client=client, tax_year=tax_year, sha256=sha).exists():
            skipped += 1
            continue

        key = _upload_bytes(firm, doc_id, content)

        # Documents with linked tax forms are already "extracted" (JSON IS the data).
        status = "review_ready" if linked else "uploaded"

        doc = Document.objects.create(
            id=doc_id,
            firm=firm,
            client=client,
            tax_year=tax_year,
            form_kind=form_kind,
            storage_key=key,
            sha256=sha,
            size_bytes=len(content),
            mime_type=mime,
            status=status,
        )
        doc_map[receipt["receipt_id"]] = doc
        created_docs += 1

        # Populate ExtractedFields from the tax form JSON.
        if linked and status == "review_ready":
            json_path = DEMO_DIR / linked[0]
            if json_path.exists():
                n = _seed_extracted_fields(doc, json.loads(json_path.read_text()), form_kind)
                created_fields += n

    print(f"  Documents: {created_docs} created, {skipped} skipped (dups/missing client)")
    print(f"  ExtractedFields: {created_fields} loaded from JSON")
    return doc_map


def _seed_extracted_fields(doc: Document, data: dict, form_kind: str) -> int:
    """
    Extract fields from a tax form JSON into ExtractedField rows.
    The JSON is the structured extraction result — confidence = 1.0 (source of truth).
    """
    fields: dict[str, tuple[str, int | None]] = {}  # key → (value_text, value_minor_units)

    if form_kind == "w2":
        fields = {
            "employer_ein": (str(data.get("employer", {}).get("ein", "")), None),
            "employer_name": (str(data.get("employer", {}).get("name", "")), None),
            "employee_tin": (str(data.get("employee", {}).get("ssn", "")), None),
            "box_1_wages": (str(data.get("box_1_wages_tips_other_comp", "")),
                            _to_minor_units(data.get("box_1_wages_tips_other_comp"))),
            "box_2_fed_withheld": (str(data.get("box_2_federal_income_tax_withheld", "")),
                                   _to_minor_units(data.get("box_2_federal_income_tax_withheld"))),
            "box_3_ss_wages": (str(data.get("box_3_social_security_wages", "")),
                               _to_minor_units(data.get("box_3_social_security_wages"))),
            "box_4_ss_withheld": (str(data.get("box_4_social_security_tax_withheld", "")),
                                  _to_minor_units(data.get("box_4_social_security_tax_withheld"))),
            "box_5_medicare_wages": (str(data.get("box_5_medicare_wages_tips", "")),
                                     _to_minor_units(data.get("box_5_medicare_wages_tips"))),
            "box_6_medicare_withheld": (str(data.get("box_6_medicare_tax_withheld", "")),
                                        _to_minor_units(data.get("box_6_medicare_tax_withheld"))),
            "tax_year": (str(data.get("tax_year", "")), None),
        }

    elif form_kind in ("1099_nec", "1099_misc"):
        # 1099-NEC files have a "forms" array; use first form's data.
        forms = data.get("forms", [data])
        f = forms[0] if forms else {}
        fields = {
            "payer_ein": (str(f.get("payer", {}).get("ein", "")), None),
            "payer_name": (str(f.get("payer", {}).get("name", "")), None),
            "recipient_tin": (str(f.get("recipient", {}).get("tin", "")), None),
            "box_1_nec": (str(f.get("box_1_nonemployee_compensation", "")),
                          _to_minor_units(f.get("box_1_nonemployee_compensation"))),
            "box_4_fed_withheld": (str(f.get("box_4_federal_income_tax_withheld", "")),
                                   _to_minor_units(f.get("box_4_federal_income_tax_withheld"))),
            "tax_year": (str(data.get("tax_year", "")), None),
        }

    elif form_kind == "1099_int":
        forms = data.get("forms", [data])
        f = forms[0] if forms else {}
        fields = {
            "payer_ein": (str(f.get("payer", {}).get("ein", "")), None),
            "payer_name": (str(f.get("payer", {}).get("name", "")), None),
            "recipient_tin": (str(f.get("recipient", {}).get("tin", "")), None),
            "box_1_interest": (str(f.get("box_1_interest_income", "")),
                               _to_minor_units(f.get("box_1_interest_income"))),
            "box_3_us_savings_bond": (str(f.get("box_3_interest_on_us_treasury", "")),
                                      _to_minor_units(f.get("box_3_interest_on_us_treasury"))),
            "box_4_fed_withheld": (str(f.get("box_4_federal_income_tax_withheld", "")),
                                   _to_minor_units(f.get("box_4_federal_income_tax_withheld"))),
            "tax_year": (str(data.get("tax_year", "")), None),
        }

    elif form_kind == "1099_div":
        forms = data.get("forms", [data])
        f = forms[0] if forms else {}
        fields = {
            "payer_ein": (str(f.get("payer", {}).get("ein", "")), None),
            "payer_name": (str(f.get("payer", {}).get("name", "")), None),
            "recipient_tin": (str(f.get("recipient", {}).get("tin", "")), None),
            "box_1a_ordinary_dividends": (str(f.get("box_1a_total_ordinary_dividends", "")),
                                          _to_minor_units(f.get("box_1a_total_ordinary_dividends"))),
            "box_1b_qualified_dividends": (str(f.get("box_1b_qualified_dividends", "")),
                                           _to_minor_units(f.get("box_1b_qualified_dividends"))),
            "box_2a_total_cap_gain": (str(f.get("box_2a_total_capital_gain_distribution", "")),
                                      _to_minor_units(f.get("box_2a_total_capital_gain_distribution"))),
            "box_4_fed_withheld": (str(f.get("box_4_federal_income_tax_withheld", "")),
                                   _to_minor_units(f.get("box_4_federal_income_tax_withheld"))),
            "tax_year": (str(data.get("tax_year", "")), None),
        }

    count = 0
    for key, (value_text, value_minor_units) in fields.items():
        if not value_text or value_text in ("", "None", "nan"):
            continue
        try:
            ExtractedField.objects.update_or_create(
                document=doc,
                key=key,
                defaults={
                    "firm": doc.firm,
                    "value_text": value_text,
                    "value_minor_units": value_minor_units,
                    "confidence": 1.0,  # JSON source of truth
                    "source_page": None,
                },
            )
            count += 1
        except Exception:
            pass

    return count


# ── W2 OCR demo document ──────────────────────────────────────────────────

def seed_w2_ocr_demo(firm: Firm, client_map: dict[str, Client]) -> None:
    """
    Upload the raw W2_XL_input_clean_1000.pdf for the first client as an
    unextracted document — this is the target for OCR pipeline testing.
    """
    pdf_path = DEMO_DIR / "W2_XL_input_clean_1000.pdf"
    if not pdf_path.exists():
        print("  W2 OCR demo PDF not found — skipping.")
        return

    # Attach to C0001 (first client, S-Corp with also_files_1040=true → has W-2)
    client = client_map.get("C0001")
    if client is None:
        print("  C0001 not found — skipping W2 OCR demo.")
        return

    content = pdf_path.read_bytes()
    sha = _sha(content)
    tax_year = 2024

    if Document.objects.filter(firm=firm, client=client, tax_year=tax_year, sha256=sha).exists():
        print("  W2 OCR demo document already seeded.")
        return

    doc_id = uuid.uuid4()
    key = _upload_bytes(firm, doc_id, content)
    Document.objects.create(
        id=doc_id,
        firm=firm,
        client=client,
        tax_year=tax_year,
        form_kind="w2",
        storage_key=key,
        sha256=sha,
        size_bytes=len(content),
        mime_type="application/pdf",
        status="uploaded",  # raw — triggers OCR pipeline
    )
    print(f"  W2 OCR demo PDF uploaded ({len(content):,} bytes) → status=uploaded, ready for extraction.")


# ── main ──────────────────────────────────────────────────────────────────

def seed_all() -> None:
    print("=== Clearing existing data ===")
    clear_all()

    print("\n=== Seeding firm + staff ===")
    firm, staff_map = seed_firm_and_staff()

    print("\n=== Seeding clients ===")
    client_map = seed_clients(firm)

    print("\n=== Seeding documents + extracted fields from receipt history ===")
    seed_documents(firm, client_map)

    print("\n=== Seeding W2 OCR demo document ===")
    seed_w2_ocr_demo(firm, client_map)

    print(f"\n=== Done ===")
    print(f"  Firm:          {Firm.objects.count()}")
    print(f"  Users:         {User.objects.count()}")
    print(f"  Clients:       {Client.objects.count()}")
    print(f"  Documents:     {Document.objects.count()}")
    print(f"  ExtractedFields:{ExtractedField.objects.count()}")
    print()
    print("Run the extraction pipeline on status='uploaded' documents to process the W2 PDF.")


if __name__ == "__main__":
    seed_all()
