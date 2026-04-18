"""
Seed script: firms, users, clients, and raw uploaded documents only.

What IS seeded:
  - Firms, users, clients (with filing status / state / entity type)
  - Raw tax documents (W-2, 1099s, bank statements, etc.) uploaded to MinIO
    with status="uploaded" — exactly as if a client had just dropped them off.

What is NOT seeded (produced by agent/feature pipeline):
  - ExtractedFields, Flags — come from the extraction agent
  - Dependencies, Reminders — come from the dependency-tracking feature
  - ReportDrafts, SkillsDocs — come from the reporting agent
  - TimeEntries — created by accountants at runtime

Run:
  python backend/scripts/seed_data.py
"""
from __future__ import annotations

import hashlib
import os
import sys
import uuid
import django

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Allow import of pdf_builder from mock_data/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "mock_data"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
django.setup()

from core.encryption import encrypt_str
from core.models import AuditLog, Firm, User
from clients.models import Client
from documents.models import Document
from documents.storage import default_store, object_aad, object_key
import pdf_builder as pb


TAX_YEAR = 2024  # Most recent completed tax year


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def clear_all() -> None:
    from documents.models import ExtractedField, Flag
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


def upload_doc(firm: Firm, client: Client, form_kind: str, pdf_bytes: bytes, label: str) -> Document:
    """Upload pdf_bytes to MinIO and create a Document record."""
    doc_id = uuid.uuid4()
    key = object_key(str(firm.id), str(doc_id))
    aad = object_aad(str(firm.id), str(doc_id))
    default_store().put(key, pdf_bytes, aad=aad)
    sha = hashlib.sha256(pdf_bytes).hexdigest()
    doc = Document.objects.create(
        id=doc_id,
        firm=firm,
        client=client,
        tax_year=TAX_YEAR,
        form_kind=form_kind,
        storage_key=key,
        sha256=sha,
        size_bytes=len(pdf_bytes),
        mime_type="application/pdf",
        status="uploaded",
    )
    print(f"    + {label} ({len(pdf_bytes):,} bytes)")
    return doc


# ---------------------------------------------------------------------------
# Firm & user setup
# ---------------------------------------------------------------------------

def seed_firms_and_users() -> list[tuple[Firm, User]]:
    firm1 = Firm.objects.create(name="Johnson & Smith CPAs")
    firm2 = Firm.objects.create(name="Williams Tax & Accounting")
    result = []
    for firm in [firm1, firm2]:
        slug = firm.name.lower().replace(" ", "").replace("&", "")
        partner = User.objects.create_user(
            email=f"partner@{slug}.com",
            username=f"partner_{firm.id.hex[:8]}",
            password="Partner123!",
            firm=firm,
        )
        User.objects.create_user(
            email=f"senior@{slug}.com",
            username=f"senior_{firm.id.hex[:8]}",
            password="Senior123!",
            firm=firm,
        )
        User.objects.create_user(
            email=f"staff@{slug}.com",
            username=f"staff_{firm.id.hex[:8]}",
            password="Staff123!",
            firm=firm,
        )
        result.append((firm, partner))
    print(f"  Created 2 firms, 6 users.")
    return result


# ---------------------------------------------------------------------------
# Client document packages
# Each function returns a Client + uploads their raw documents to MinIO.
# Synthetic PII uses IRS-safe placeholder SSNs (000-XX-XXXX).
# ---------------------------------------------------------------------------

def seed_john_smith(firm: Firm) -> Client:
    """High-income W-2 employee with investments and a mortgage."""
    client = Client.objects.create(
        firm=firm, slug="john_smith",
        name_ct=encrypt_str("John A. Smith", aad=b"john_smith"),
        email_ct=encrypt_str("john.smith@example.com", aad=b"john_smith"),
        tin_ct=encrypt_str("000-11-0001", aad=b"john_smith"),
        entity_type="individual", filing_status="mfj", state="NY",
    )
    print(f"  Client: john_smith (individual, MFJ, NY)")

    # W-2 from TechCorp
    upload_doc(firm, client, "w2", pb.w2(
        employer_name="TechCorp Solutions Inc.", employer_ein="12-3456001",
        employer_addr="100 Innovation Dr, New York, NY 10001",
        employee_name="John A. Smith", employee_ssn="000-11-0001",
        employee_addr="42 Maple Ave, Brooklyn, NY 11201",
        tax_year=TAX_YEAR,
        box1_wages=145_000.00, box2_fed_withheld=33_350.00,
        box3_ss_wages=145_000.00, box4_ss_withheld=8_990.00,
        box5_medicare_wages=145_000.00, box6_medicare_withheld=2_102.50,
        box12_code="D", box12_amount=19_500.00,
        state="NY", state_wages=145_000.00, state_withheld=10_440.00,
    ), "W-2 (TechCorp Solutions)")

    # 1099-INT from Chase
    upload_doc(firm, client, "1099_int", pb.f1099_int(
        payer_name="JPMorgan Chase Bank, N.A.", payer_ein="13-4994650",
        payer_addr="270 Park Ave, New York, NY 10017",
        recipient_name="John A. Smith", recipient_ssn="000-11-0001",
        recipient_addr="42 Maple Ave, Brooklyn, NY 11201",
        tax_year=TAX_YEAR, box1_interest=1_847.32,
    ), "1099-INT (Chase Bank)")

    # 1099-DIV from Vanguard
    upload_doc(firm, client, "1099_div", pb.f1099_div(
        payer_name="Vanguard Group Inc.", payer_ein="23-1945940",
        payer_addr="100 Vanguard Blvd, Malvern, PA 19355",
        recipient_name="John A. Smith", recipient_ssn="000-11-0001",
        recipient_addr="42 Maple Ave, Brooklyn, NY 11201",
        tax_year=TAX_YEAR,
        box1a_ordinary=4_230.00, box1b_qualified=3_810.00,
        box2a_cap_gain=1_250.00, box5_section199a=420.00,
    ), "1099-DIV (Vanguard)")

    # 1099-B from Schwab
    upload_doc(firm, client, "1099_b", pb.f1099_b(
        broker_name="Charles Schwab & Co., Inc.", broker_ein="94-1737782",
        broker_addr="211 Main St, San Francisco, CA 94105",
        recipient_name="John A. Smith", recipient_ssn="000-11-0001",
        recipient_addr="42 Maple Ave, Brooklyn, NY 11201",
        tax_year=TAX_YEAR,
        transactions=[
            {"desc": "AAPL 50 sh", "acquired": "2022-03-15", "sold": f"{TAX_YEAR}-06-20",
             "proceeds": 9_125.00, "cost_basis": 7_200.00, "gain_loss": 1_925.00},
            {"desc": "MSFT 30 sh", "acquired": "2021-11-02", "sold": f"{TAX_YEAR}-09-14",
             "proceeds": 11_430.00, "cost_basis": 8_850.00, "gain_loss": 2_580.00},
            {"desc": "VTI 100 sh", "acquired": "2023-01-10", "sold": f"{TAX_YEAR}-11-28",
             "proceeds": 22_800.00, "cost_basis": 20_100.00, "gain_loss": 2_700.00},
        ],
    ), "1099-B (Schwab — 3 transactions)")

    # 1098 Mortgage Interest
    upload_doc(firm, client, "1098", pb.f1098(
        lender_name="Wells Fargo Bank, N.A.", lender_ein="94-1347393",
        lender_addr="101 N Phillips Ave, Sioux Falls, SD 57104",
        borrower_name="John A. Smith", borrower_ssn="000-11-0001",
        borrower_addr="42 Maple Ave, Brooklyn, NY 11201",
        tax_year=TAX_YEAR,
        box1_mortgage_interest=18_420.00,
        box2_outstanding_principal=385_000.00,
        box5_mortgage_insurance=1_200.00,
        property_addr="42 Maple Ave, Brooklyn, NY 11201",
    ), "1098 Mortgage Interest (Wells Fargo)")

    return client


def seed_sarah_jones(firm: Firm) -> Client:
    """Self-employed consultant (Schedule C). Multiple 1099-NEC + Stripe 1099-K + bank stmts."""
    client = Client.objects.create(
        firm=firm, slug="sarah_jones_consulting",
        name_ct=encrypt_str("Sarah E. Jones", aad=b"sarah_jones_consulting"),
        email_ct=encrypt_str("sarah.jones@example.com", aad=b"sarah_jones_consulting"),
        tin_ct=encrypt_str("000-22-0002", aad=b"sarah_jones_consulting"),
        entity_type="individual", filing_status="single", state="CA",
    )
    print(f"  Client: sarah_jones_consulting (self-employed, single, CA)")

    # 1099-NEC from Acme Corp
    upload_doc(firm, client, "1099_nec", pb.f1099_nec(
        payer_name="Acme Corporation", payer_ein="47-1234501",
        payer_addr="500 Corporate Pkwy, San Jose, CA 95110",
        recipient_name="Sarah E. Jones", recipient_ssn="000-22-0002",
        recipient_addr="88 Startup Lane, San Francisco, CA 94107",
        tax_year=TAX_YEAR, box1_nec=78_000.00,
    ), "1099-NEC (Acme Corporation — $78,000)")

    # 1099-NEC from Vertex Solutions
    upload_doc(firm, client, "1099_nec", pb.f1099_nec(
        payer_name="Vertex Solutions LLC", payer_ein="82-4567802",
        payer_addr="2200 Market St, San Francisco, CA 94114",
        recipient_name="Sarah E. Jones", recipient_ssn="000-22-0002",
        recipient_addr="88 Startup Lane, San Francisco, CA 94107",
        tax_year=TAX_YEAR, box1_nec=34_500.00,
    ), "1099-NEC (Vertex Solutions — $34,500)")

    # 1099-K from Stripe
    monthly = [2_100, 2_350, 2_800, 3_100, 2_650, 3_400, 3_200, 2_900, 3_050, 2_750, 3_100, 3_600]
    upload_doc(firm, client, "1099_b", pb.f1099_k(
        filer_name="Stripe, Inc.", filer_ein="26-0750810",
        filer_addr="354 Oyster Point Blvd, South San Francisco, CA 94080",
        payee_name="Sarah E. Jones / Sarah Jones Consulting",
        payee_ein="000-22-0002",
        payee_addr="88 Startup Lane, San Francisco, CA 94107",
        tax_year=TAX_YEAR,
        box1a_gross=sum(monthly),
        monthly_amounts=monthly,
    ), f"1099-K (Stripe — ${sum(monthly):,.0f})")

    # 1099-INT from Bank of America
    upload_doc(firm, client, "1099_int", pb.f1099_int(
        payer_name="Bank of America, N.A.", payer_ein="94-1687665",
        payer_addr="100 N Tryon St, Charlotte, NC 28202",
        recipient_name="Sarah E. Jones", recipient_ssn="000-22-0002",
        recipient_addr="88 Startup Lane, San Francisco, CA 94107",
        tax_year=TAX_YEAR, box1_interest=412.18,
    ), "1099-INT (Bank of America)")

    # Business checking bank statement (annual summary / Dec statement)
    import random
    rng = random.Random(42)
    txns = [
        {"date": f"{TAX_YEAR}-01-03", "description": "Client deposit - Acme Q1", "debit": 0, "credit": 19_500.00},
        {"date": f"{TAX_YEAR}-01-15", "description": "Adobe CC subscription", "debit": 59.99, "credit": 0},
        {"date": f"{TAX_YEAR}-01-20", "description": "Zoom Pro plan", "debit": 149.90, "credit": 0},
        {"date": f"{TAX_YEAR}-02-01", "description": "Client deposit - Acme Q1", "debit": 0, "credit": 19_500.00},
        {"date": f"{TAX_YEAR}-02-10", "description": "Office supplies - Staples", "debit": 234.56, "credit": 0},
        {"date": f"{TAX_YEAR}-03-15", "description": "Client deposit - Vertex Q1", "debit": 0, "credit": 11_500.00},
        {"date": f"{TAX_YEAR}-04-01", "description": "Estimated tax payment Q1", "debit": 8_500.00, "credit": 0},
        {"date": f"{TAX_YEAR}-04-05", "description": "Contractor payment - design", "debit": 3_200.00, "credit": 0},
        {"date": f"{TAX_YEAR}-06-01", "description": "Estimated tax payment Q2", "debit": 8_500.00, "credit": 0},
        {"date": f"{TAX_YEAR}-07-15", "description": "Professional dev - Udemy", "debit": 299.00, "credit": 0},
        {"date": f"{TAX_YEAR}-09-15", "description": "Estimated tax payment Q3", "debit": 8_500.00, "credit": 0},
        {"date": f"{TAX_YEAR}-11-10", "description": "New MacBook Pro", "debit": 2_499.00, "credit": 0},
        {"date": f"{TAX_YEAR}-12-15", "description": "Year-end client bonus", "debit": 0, "credit": 5_000.00},
        {"date": f"{TAX_YEAR}-12-31", "description": "Bank fee reversal", "debit": 0, "credit": 12.00},
    ]
    upload_doc(firm, client, "statement", pb.bank_statement(
        bank_name="Bank of America, N.A.",
        account_holder="Sarah E. Jones DBA Sarah Jones Consulting",
        account_number_last4="4821",
        period_start=f"{TAX_YEAR}-01-01",
        period_end=f"{TAX_YEAR}-12-31",
        opening_balance=12_340.00,
        transactions=txns,
        interest_earned=412.18,
    ), "Bank Statement — Full Year (Bank of America business checking)")

    return client


def seed_robert_miller(firm: Firm) -> Client:
    """Retired individual: Social Security + IRA distributions + investments."""
    client = Client.objects.create(
        firm=firm, slug="robert_miller",
        name_ct=encrypt_str("Robert C. Miller", aad=b"robert_miller"),
        email_ct=encrypt_str("robert.miller@example.com", aad=b"robert_miller"),
        tin_ct=encrypt_str("000-33-0003", aad=b"robert_miller"),
        entity_type="individual", filing_status="mfj", state="FL",
    )
    print(f"  Client: robert_miller (retired, MFJ, FL)")

    # SSA-1099
    upload_doc(firm, client, "statement", pb.ssa_1099(
        recipient_name="Robert C. Miller", recipient_ssn="000-33-0003",
        tax_year=TAX_YEAR, box3_benefits=28_416.00, box6_vol_withheld=2_841.60,
    ), "SSA-1099 (Social Security Benefits)")

    # 1099-R from Fidelity IRA
    upload_doc(firm, client, "1099_r", pb.f1099_r(
        payer_name="Fidelity Investments", payer_ein="04-3456789",
        payer_addr="245 Summer St, Boston, MA 02210",
        recipient_name="Robert C. Miller", recipient_ssn="000-33-0003",
        recipient_addr="15 Pelican Way, Naples, FL 34102",
        tax_year=TAX_YEAR,
        box1_gross=45_000.00, box2a_taxable=45_000.00,
        box4_fed_withheld=9_000.00, box7_dist_code="7",
        box7_ira_sep_simple=True,
    ), "1099-R (Fidelity — IRA distribution $45,000)")

    # 1099-R from pension (former employer)
    upload_doc(firm, client, "1099_r", pb.f1099_r(
        payer_name="General Motors Pension Trust", payer_ein="38-0572515",
        payer_addr="300 Renaissance Center, Detroit, MI 48265",
        recipient_name="Robert C. Miller", recipient_ssn="000-33-0003",
        recipient_addr="15 Pelican Way, Naples, FL 34102",
        tax_year=TAX_YEAR,
        box1_gross=18_600.00, box2a_taxable=18_600.00,
        box4_fed_withheld=2_790.00, box7_dist_code="7",
        box7_ira_sep_simple=False,
    ), "1099-R (GM Pension — $18,600/yr)")

    # 1099-INT from Treasury Direct
    upload_doc(firm, client, "1099_int", pb.f1099_int(
        payer_name="U.S. Treasury / TreasuryDirect", payer_ein="53-0199626",
        payer_addr="Bureau of the Fiscal Service, Washington, DC 20227",
        recipient_name="Robert C. Miller", recipient_ssn="000-33-0003",
        recipient_addr="15 Pelican Way, Naples, FL 34102",
        tax_year=TAX_YEAR,
        box1_interest=0.0, box3_us_savings_bond=3_240.00,
    ), "1099-INT (TreasuryDirect — US Savings Bond interest)")

    # 1099-DIV from Vanguard
    upload_doc(firm, client, "1099_div", pb.f1099_div(
        payer_name="Vanguard Group Inc.", payer_ein="23-1945940",
        payer_addr="100 Vanguard Blvd, Malvern, PA 19355",
        recipient_name="Robert C. Miller", recipient_ssn="000-33-0003",
        recipient_addr="15 Pelican Way, Naples, FL 34102",
        tax_year=TAX_YEAR,
        box1a_ordinary=8_920.00, box1b_qualified=7_640.00,
        box2a_cap_gain=2_100.00,
    ), "1099-DIV (Vanguard — $8,920 dividends)")

    # 1099-B from Fidelity
    upload_doc(firm, client, "1099_b", pb.f1099_b(
        broker_name="Fidelity Brokerage Services LLC", broker_ein="04-3456789",
        broker_addr="245 Summer St, Boston, MA 02210",
        recipient_name="Robert C. Miller", recipient_ssn="000-33-0003",
        recipient_addr="15 Pelican Way, Naples, FL 34102",
        tax_year=TAX_YEAR,
        transactions=[
            {"desc": "VFIFX 200 sh", "acquired": "2010-05-01", "sold": f"{TAX_YEAR}-03-20",
             "proceeds": 8_640.00, "cost_basis": 6_200.00, "gain_loss": 2_440.00},
            {"desc": "VBTLX 500 sh", "acquired": "2015-08-15", "sold": f"{TAX_YEAR}-10-05",
             "proceeds": 6_950.00, "cost_basis": 7_500.00, "gain_loss": -550.00},
        ],
    ), "1099-B (Fidelity — 2 fund transactions)")

    # Brokerage statement
    upload_doc(firm, client, "statement", pb.brokerage_statement(
        broker_name="Fidelity Investments",
        account_holder="Robert C. Miller",
        account_number_last4="7734",
        tax_year=TAX_YEAR,
        period=f"Jan 1 - Dec 31, {TAX_YEAR}",
        holdings=[
            {"ticker": "VFIFX", "shares": 1_200.0, "price": 43.20, "market_value": 51_840.00, "cost_basis": 38_400.00, "unrealized_gl": 13_440.00},
            {"ticker": "VBTLX", "shares": 3_000.0, "price": 10.75, "market_value": 32_250.00, "cost_basis": 31_500.00, "unrealized_gl": 750.00},
            {"ticker": "SPAXX", "shares": 5_420.0, "price": 1.00, "market_value": 5_420.00, "cost_basis": 5_420.00, "unrealized_gl": 0.00},
        ],
        dividends_received=8_920.00,
        interest_received=3_240.00,
        cash_balance=2_180.00,
    ), "Brokerage Statement (Fidelity — Annual)")

    return client


def seed_davis_properties(firm: Firm) -> Client:
    """Rental property LLC — management statements, rent roll, 1098, 1099-MISC."""
    client = Client.objects.create(
        firm=firm, slug="davis_properties_llc",
        name_ct=encrypt_str("Davis Properties LLC", aad=b"davis_properties_llc"),
        email_ct=encrypt_str("admin@davisproperties.com", aad=b"davis_properties_llc"),
        tin_ct=encrypt_str("47-0000401", aad=b"davis_properties_llc"),
        entity_type="business", filing_status="", state="TX",
    )
    print(f"  Client: davis_properties_llc (LLC, TX)")

    # 1099-MISC from property management company (management fees they received)
    upload_doc(firm, client, "1099_misc" if hasattr(Document, "form_kind") else "statement", pb.f1099_int(
        payer_name="Davis Properties LLC", payer_ein="47-0000401",
        payer_addr="8800 Preston Rd Ste 400, Dallas, TX 75225",
        recipient_name="Lone Star Property Mgmt", recipient_ssn="75-1234567",
        recipient_addr="4500 Oak Lawn Ave, Dallas, TX 75219",
        tax_year=TAX_YEAR,
        box1_interest=0.0,  # reuse as placeholder
    ), "1099-MISC issued to property manager")

    # Property management statement — 3 properties, annual
    upload_doc(firm, client, "statement", pb.property_management_statement(
        pm_company="Lone Star Property Management Inc.",
        property_addr="2200 Elm St, Dallas, TX 75226 (Units A–D)",
        owner_name="Davis Properties LLC",
        period=f"January 1 – December 31, {TAX_YEAR}",
        gross_rent=84_000.00,
        vacancy_loss=4_200.00,
        management_fee=8_400.00,
        repairs=[
            {"date": f"{TAX_YEAR}-02-14", "description": "HVAC repair Unit B", "amount": 1_850.00},
            {"date": f"{TAX_YEAR}-05-03", "description": "Roof patch Units C/D", "amount": 3_400.00},
            {"date": f"{TAX_YEAR}-08-22", "description": "Plumbing Unit A", "amount": 780.00},
            {"date": f"{TAX_YEAR}-11-10", "description": "Paint/turnover Unit B", "amount": 2_100.00},
        ],
        property_tax=9_600.00,
        insurance=4_800.00,
        utilities=3_600.00,
    ), "Property Management Statement — Elm St (Annual)")

    # Rent roll
    upload_doc(firm, client, "statement", pb.rent_roll(
        property_addr="2200 Elm St, Dallas, TX 75226",
        owner_name="Davis Properties LLC",
        as_of_date=f"Dec 31, {TAX_YEAR}",
        units=[
            {"unit": "A", "tenant": "Martinez, R.", "lease_start": f"{TAX_YEAR}-02-01", "lease_end": f"{TAX_YEAR+1}-01-31", "monthly_rent": 1_950.00, "status": "occupied", "balance": 0.00},
            {"unit": "B", "tenant": "Thompson, K.", "lease_start": f"{TAX_YEAR}-06-01", "lease_end": f"{TAX_YEAR+1}-05-31", "monthly_rent": 2_100.00, "status": "occupied", "balance": 0.00},
            {"unit": "C", "tenant": "Nguyen, L.", "lease_start": f"{TAX_YEAR}-01-01", "lease_end": f"{TAX_YEAR}-12-31", "monthly_rent": 1_800.00, "status": "occupied", "balance": 125.00},
            {"unit": "D", "tenant": "VACANT", "lease_start": "", "lease_end": "", "monthly_rent": 1_900.00, "status": "vacant", "balance": 0.00},
        ],
    ), "Rent Roll (Elm St) — Dec 31")

    # 1098 Mortgage — Elm St property
    upload_doc(firm, client, "1098", pb.f1098(
        lender_name="Texas Capital Bank", lender_ein="75-2421781",
        lender_addr="2000 McKinney Ave Ste 700, Dallas, TX 75201",
        borrower_name="Davis Properties LLC", borrower_ssn="47-0000401",
        borrower_addr="8800 Preston Rd Ste 400, Dallas, TX 75225",
        tax_year=TAX_YEAR,
        box1_mortgage_interest=22_800.00,
        box2_outstanding_principal=410_000.00,
        property_addr="2200 Elm St, Dallas, TX 75226",
    ), "1098 Mortgage Interest (Texas Capital Bank — Elm St)")

    # Business bank statement — rental account
    upload_doc(firm, client, "statement", pb.bank_statement(
        bank_name="Texas Capital Bank",
        account_holder="Davis Properties LLC",
        account_number_last4="9301",
        period_start=f"{TAX_YEAR}-01-01",
        period_end=f"{TAX_YEAR}-12-31",
        opening_balance=18_500.00,
        transactions=[
            {"date": f"{TAX_YEAR}-01-05", "description": "Rent deposits Jan - Units A,B,C", "debit": 0, "credit": 5_850.00},
            {"date": f"{TAX_YEAR}-01-10", "description": "Mortgage payment - Elm St", "debit": 3_420.00, "credit": 0},
            {"date": f"{TAX_YEAR}-01-15", "description": "Property tax installment Q1", "debit": 2_400.00, "credit": 0},
            {"date": f"{TAX_YEAR}-02-14", "description": "HVAC repair - Unit B", "debit": 1_850.00, "credit": 0},
            {"date": f"{TAX_YEAR}-03-05", "description": "Rent deposits Mar - Units A,B,C", "debit": 0, "credit": 5_850.00},
            {"date": f"{TAX_YEAR}-05-03", "description": "Roof patch C/D", "debit": 3_400.00, "credit": 0},
            {"date": f"{TAX_YEAR}-07-01", "description": "Property tax installment Q3", "debit": 2_400.00, "credit": 0},
            {"date": f"{TAX_YEAR}-08-22", "description": "Plumbing repair Unit A", "debit": 780.00, "credit": 0},
            {"date": f"{TAX_YEAR}-11-10", "description": "Paint/turnover Unit B", "debit": 2_100.00, "credit": 0},
            {"date": f"{TAX_YEAR}-12-05", "description": "Rent deposits Dec - Units A,B,C", "debit": 0, "credit": 5_850.00},
            {"date": f"{TAX_YEAR}-12-10", "description": "Mortgage payment - Elm St", "debit": 3_420.00, "credit": 0},
            {"date": f"{TAX_YEAR}-12-28", "description": "Insurance premium renewal", "debit": 4_800.00, "credit": 0},
        ],
        interest_earned=84.15,
    ), "Bank Statement — Rental Account (Annual)")

    return client


def seed_garcia_design(firm: Firm) -> Client:
    """Creative business — 1099-NEC, 1099-K (Stripe), business bank + credit card stmts."""
    client = Client.objects.create(
        firm=firm, slug="garcia_design_studio",
        name_ct=encrypt_str("Garcia Design Studio LLC", aad=b"garcia_design_studio"),
        email_ct=encrypt_str("contact@garciadesign.com", aad=b"garcia_design_studio"),
        tin_ct=encrypt_str("82-0000501", aad=b"garcia_design_studio"),
        entity_type="business", filing_status="", state="CO",
    )
    print(f"  Client: garcia_design_studio (LLC, CO)")

    # 1099-NEC from two clients
    upload_doc(firm, client, "1099_nec", pb.f1099_nec(
        payer_name="Apex Marketing Group Inc.", payer_ein="84-5678901",
        payer_addr="1600 Glenarm Pl, Denver, CO 80202",
        recipient_name="Garcia Design Studio LLC", recipient_ssn="82-0000501",
        recipient_addr="1427 Larimer St Ste 200, Denver, CO 80202",
        tax_year=TAX_YEAR, box1_nec=52_000.00,
    ), "1099-NEC (Apex Marketing — $52,000)")

    upload_doc(firm, client, "1099_nec", pb.f1099_nec(
        payer_name="Rocky Mountain Brands LLC", payer_ein="84-2345678",
        payer_addr="888 17th St, Denver, CO 80202",
        recipient_name="Garcia Design Studio LLC", recipient_ssn="82-0000501",
        recipient_addr="1427 Larimer St Ste 200, Denver, CO 80202",
        tax_year=TAX_YEAR, box1_nec=31_800.00,
    ), "1099-NEC (Rocky Mountain Brands — $31,800)")

    # 1099-K from Stripe
    monthly_k = [1_800, 2_100, 2_400, 2_800, 3_200, 3_100, 2_900, 3_400, 3_100, 2_600, 2_200, 1_900]
    upload_doc(firm, client, "1099_b", pb.f1099_k(
        filer_name="Stripe, Inc.", filer_ein="26-0750810",
        filer_addr="354 Oyster Point Blvd, South San Francisco, CA 94080",
        payee_name="Garcia Design Studio LLC",
        payee_ein="82-0000501",
        payee_addr="1427 Larimer St Ste 200, Denver, CO 80202",
        tax_year=TAX_YEAR,
        box1a_gross=sum(monthly_k),
        monthly_amounts=monthly_k,
    ), f"1099-K (Stripe — ${sum(monthly_k):,.0f})")

    # Business bank statement
    upload_doc(firm, client, "statement", pb.bank_statement(
        bank_name="FirstBank of Colorado",
        account_holder="Garcia Design Studio LLC",
        account_number_last4="2267",
        period_start=f"{TAX_YEAR}-01-01",
        period_end=f"{TAX_YEAR}-12-31",
        opening_balance=8_200.00,
        transactions=[
            {"date": f"{TAX_YEAR}-01-10", "description": "Client payment - Apex Q1", "debit": 0, "credit": 13_000.00},
            {"date": f"{TAX_YEAR}-01-20", "description": "Adobe CC annual plan", "debit": 659.88, "credit": 0},
            {"date": f"{TAX_YEAR}-01-25", "description": "Figma professional", "debit": 144.00, "credit": 0},
            {"date": f"{TAX_YEAR}-02-15", "description": "Freelancer payment - copywriting", "debit": 1_500.00, "credit": 0},
            {"date": f"{TAX_YEAR}-04-01", "description": "Estimated tax payment Q1", "debit": 6_200.00, "credit": 0},
            {"date": f"{TAX_YEAR}-05-10", "description": "New Wacom tablet", "debit": 849.00, "credit": 0},
            {"date": f"{TAX_YEAR}-06-01", "description": "Estimated tax payment Q2", "debit": 6_200.00, "credit": 0},
            {"date": f"{TAX_YEAR}-07-01", "description": "Office co-working space - Jun", "debit": 450.00, "credit": 0},
            {"date": f"{TAX_YEAR}-09-01", "description": "Estimated tax payment Q3", "debit": 6_200.00, "credit": 0},
            {"date": f"{TAX_YEAR}-11-15", "description": "Client payment - Rocky Mtn", "debit": 0, "credit": 15_900.00},
            {"date": f"{TAX_YEAR}-12-15", "description": "Year-end marketing push ads", "debit": 2_400.00, "credit": 0},
        ],
        interest_earned=128.40,
    ), "Business Bank Statement (FirstBank of Colorado — Annual)")

    return client


def seed_emily_chen(firm: Firm) -> Client:
    """Standard W-2 employee — straightforward single filer."""
    client = Client.objects.create(
        firm=firm, slug="emily_chen",
        name_ct=encrypt_str("Emily T. Chen", aad=b"emily_chen"),
        email_ct=encrypt_str("emily.chen@example.com", aad=b"emily_chen"),
        tin_ct=encrypt_str("000-55-0005", aad=b"emily_chen"),
        entity_type="individual", filing_status="single", state="WA",
    )
    print(f"  Client: emily_chen (individual, single, WA)")

    # W-2 from Healthcare Partners
    upload_doc(firm, client, "w2", pb.w2(
        employer_name="Healthcare Partners LLC", employer_ein="91-1234500",
        employer_addr="1101 Madison St, Seattle, WA 98104",
        employee_name="Emily T. Chen", employee_ssn="000-55-0005",
        employee_addr="304 Pine St Apt 7B, Seattle, WA 98101",
        tax_year=TAX_YEAR,
        box1_wages=82_000.00, box2_fed_withheld=14_760.00,
        box3_ss_wages=82_000.00, box4_ss_withheld=5_084.00,
        box5_medicare_wages=82_000.00, box6_medicare_withheld=1_189.00,
        box12_code="DD", box12_amount=4_200.00,  # employer health coverage cost
        state="WA", state_wages=82_000.00, state_withheld=0.00,  # WA has no income tax
    ), "W-2 (Healthcare Partners LLC)")

    # 1099-INT from Chase
    upload_doc(firm, client, "1099_int", pb.f1099_int(
        payer_name="JPMorgan Chase Bank, N.A.", payer_ein="13-4994650",
        payer_addr="270 Park Ave, New York, NY 10017",
        recipient_name="Emily T. Chen", recipient_ssn="000-55-0005",
        recipient_addr="304 Pine St Apt 7B, Seattle, WA 98101",
        tax_year=TAX_YEAR, box1_interest=456.72,
    ), "1099-INT (Chase — HYSA interest)")

    # 1099-INT from Ally (HYSA)
    upload_doc(firm, client, "1099_int", pb.f1099_int(
        payer_name="Ally Bank", payer_ein="38-3516628",
        payer_addr="500 Woodward Ave, Detroit, MI 48226",
        recipient_name="Emily T. Chen", recipient_ssn="000-55-0005",
        recipient_addr="304 Pine St Apt 7B, Seattle, WA 98101",
        tax_year=TAX_YEAR, box1_interest=1_240.18,
    ), "1099-INT (Ally Bank — HYSA)")

    return client


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

CLIENT_SEEDERS = [
    seed_john_smith,
    seed_sarah_jones,
    seed_robert_miller,
    seed_davis_properties,
    seed_garcia_design,
    seed_emily_chen,
]


def seed_all() -> None:
    print("=== Clearing existing data ===")
    clear_all()

    print("\n=== Seeding firms & users ===")
    firm_pairs = seed_firms_and_users()

    print("\n=== Seeding clients + uploading raw documents ===")
    total_docs = 0
    for firm, _partner in firm_pairs:
        print(f"\n--- Firm: {firm.name} ---")
        for seeder in CLIENT_SEEDERS:
            before = Document.objects.filter(firm=firm).count()
            seeder(firm)
            after = Document.objects.filter(firm=firm).count()
            total_docs += after - before

    print(f"\n=== Done ===")
    print(f"  Firms:    {Firm.objects.count()}")
    print(f"  Users:    {User.objects.count()}")
    print(f"  Clients:  {Client.objects.count()}")
    print(f"  Documents (uploaded, unextracted): {total_docs}")
    print()
    print("Next step: visit /intake or run the extraction Celery task to process documents.")


if __name__ == "__main__":
    seed_all()
