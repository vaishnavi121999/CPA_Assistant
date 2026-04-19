#!/usr/bin/env python3
"""
CPA Firm Demo Data Generator (v2 — past-only raw data)
========================================================

Generates RAW OBSERVATIONAL DATA only. Nothing predicted, expected, or planned.
Every record is something that ALREADY HAPPENED. Your AI agents will consume
this and produce optimizations (expectations, plans, reminders) on top.

Scenario: mid-size CPA firm, peak busy season. Staff drowning in document
chasing and manual client reporting. The raw data reflects that pain.

RAW data emitted:
  - staff.json              Accountant roster
  - clients.json            CRM records (no churn scores, no risk predictions)
  - document_receipt_history.json   What clients have SENT us, across years
  - work_log.json           Hours staff have BURNED (incl. doc-chasing waste)
  - emails.json             Past correspondence — references actual documents
  - meeting_transcripts.json        Past meetings — raw, no AI summaries
  - legislative_updates.json        External facts
  - invoice_index.json      Sample invoice PDFs
  - bank_statement_index.json       Sample bank statement PDFs
  - tax_forms/              Per-client W-2, 1099 (NEC/INT/DIV/MISC),
                            1120-S + K-1, 1065 + K-1 — all as JSON

CORRELATION: emails reference specific documents from receipt history.
Meeting topics match the client's entity type and filed tax forms.
Work log "doc chasing" entries correspond to clients with slow responsiveness.

NOT emitted (your agents produce these):
  - Document expectations    (agent infers what each client still owes)
  - Task queue / plans       (agent plans who works on what next)
  - Engagement profitability (agent analyzes)
  - Churn / risk scores      (agent infers)
  - Queued reminders         (agent schedules)

Usage:  python generate_cpa_demo_data.py
Output: ./cpa_demo_data/
"""

import json
import random
from datetime import datetime, timedelta, date
from pathlib import Path
from faker import Faker

try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False

try:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    from reportlab.lib import colors
    from reportlab.lib.units import inch
    HAS_REPORTLAB = True
except ImportError:
    HAS_REPORTLAB = False

# ============================================================================
# CONFIG
# ============================================================================
fake = Faker("en_US")
Faker.seed(42)
random.seed(42)

OUTPUT = Path("cpa_demo_data")
TODAY = date(2026, 3, 15)
FIRM_NAME = "Henderson & Associates"
FIRM_DOMAIN = "hendersonassociates.com"
N_CLIENTS = 150
PRIOR_TAX_YEARS = [2023, 2024]
CURRENT_TAX_YEAR = 2025


# ============================================================================
# Fake TIN helpers — use reserved ranges that can't collide with real IDs
# ============================================================================
def fake_ssn():
    # Area numbers 900-999 are reserved by SSA
    return f"9{random.randint(10,99)}-{random.randint(10,99)}-{random.randint(1000,9999)}"

def fake_ein():
    # 99- prefix is safe for synthetic data
    return f"99-{random.randint(1000000, 9999999)}"


# ============================================================================
# SEC EDGAR real company names (with fallback)
# ============================================================================
def fetch_edgar_companies():
    if HAS_REQUESTS:
        try:
            r = requests.get(
                "https://www.sec.gov/files/company_tickers.json",
                headers={"User-Agent": "CPA Demo Generator contact@example.com"},
                timeout=15,
            )
            if r.status_code == 200:
                names = [v["title"] for v in r.json().values()]
                random.shuffle(names)
                return [n for n in names if len(n) < 60][:400]
        except Exception as e:
            print(f"  [info] EDGAR fetch failed ({e}); using curated fallback")
    return [
        "Meridian Industrial Holdings", "Cascade Manufacturing Corp",
        "Ridgeline Logistics LLC", "Ironwood Construction Group",
        "Summit Consulting Partners", "Bluestone Capital Management",
        "Oakridge Real Estate Holdings", "Crestline Property Management LLC",
        "Northshore Development Partners", "Evergreen Healthcare Services",
        "Clearwater Diagnostics Inc", "Pinnacle Medical Group PC",
        "Redline Automotive Group", "Sterling Auto Holdings LLC",
        "Freeway Motors Corp", "Harbor View Hospitality LLC",
        "Seaside Restaurant Group", "Urban Plate Holdings Inc",
        "Trailhead Outdoor Retailers", "Canyon Ridge Apparel Co",
        "Downtown Mercantile LLC", "Vertex Software Solutions",
        "Cloudpath Technologies Inc", "Nimbus Data Systems LLC",
        "Brightline Media Group", "Stagehouse Productions LLC",
        "Forefront Creative Agency", "Harvest Moon Organics",
        "Goldleaf Agricultural Partners", "Riverbend Farms LLC",
        "Anchor Freight Services", "Crossroads Distribution Inc",
        "Interstate Logistics Group", "Blackwater Energy Holdings",
        "Solaris Power Partners LLC", "Northfield Utilities Corp",
        "Copper Canyon Mining LLC", "Bedrock Materials Inc",
        "Quarry Hill Aggregates Co", "Hillcrest Financial Advisors",
        "Bayshore Wealth Management LLC", "Providence Capital Group",
        "Willowbrook Senior Living LLC", "Maplewood Care Partners Inc",
        "Sunnyside Assisted Living Group", "Cornerstone Insurance Brokers",
        "Keystone Risk Partners LLC", "Fairway Benefits Group",
        "Brightwood Academy Inc", "Westfield Education Partners",
        "Learning Tree Childcare LLC", "Tidewater Shipping Co",
        "Portside Marine Holdings", "Gulfstream Freight LLC",
        "Silver Oak Vineyards LLC", "Highland Spirits Distillery Inc",
        "Ember & Oak Brewing Co", "Riverstone Dental Group",
        "Bright Smile Orthodontics PC", "Pine Valley Optometry LLC",
        "Keystone Veterinary Partners", "Four Paws Animal Hospital LLC",
        "Meadow Brook Equine Services", "Prairie Wind Solar LLC",
        "Coastal Breeze Renewables Inc", "Mountain Ridge Wind Partners",
        "Granite State Construction LLC", "Timberline Builders Inc",
        "Hammerhead General Contractors", "Velocity Athletics Group",
        "Trailblaze Fitness LLC", "Peak Performance Training Inc",
        "Birchwood Capital Partners LLC", "Sycamore Private Equity Fund",
        "Fieldstone Investment Group", "Copperfield Publishing House",
        "Inkwell Press LLC", "Northfield Media Holdings Inc",
        "Greenfield Landscaping Co", "Stoneybrook Garden Design LLC",
        "Oak & Ivy Outdoor Services", "Lakeview Marina Partners",
        "Bayview Yacht Club LLC", "Seaborne Charters Inc",
        "Mountainview Ski Holdings", "Whitepeak Resort LLC",
        "Ridgeback Adventure Tours Inc", "Carbon Forge Metalworks",
        "Forge & Anvil Fabrication LLC", "Ironside Welding Services Inc",
        "Sapphire Hotels Group", "Emerald Coast Hospitality LLC",
        "Pearl District Inns Corp", "Crimson Peak Mining Co",
        "Amber Ridge Natural Resources", "Jade Valley Exploration LLC",
        "Fieldtown Family Practice PC", "Elmgrove Pediatrics LLC",
        "Westside Urgent Care Inc", "Juniper Tech Ventures",
        "Redwood Labs LLC", "Cedar Bridge Innovations Inc",
        "Harbor Point Realty LLC", "Lighthouse Properties Inc",
        "Driftwood Real Estate Partners", "Plum Street Bakery LLC",
        "Maple & Main Coffee Roasters", "Cherry Lane Catering Co",
        "Trellis Farms Organic Co-op", "Pasture Lane Dairy LLC",
        "Clover Hollow Meats Inc", "Arrowhead Defense Systems",
        "Shieldwall Security LLC", "Vanguard Tactical Services Inc",
        "Compass Pediatric Therapy LLC", "North Star Speech Services",
        "Milestone Developmental Group", "Bronze Oak Antiques LLC",
        "Vintage Vault Holdings", "Estate Brokers of the Bay Area LLC",
        "Crestwood Property Developers", "Hillside Homes Inc",
        "Parkside Residential LLC", "Beacon Hill Legal Services PC",
        "Riverfront Litigation Group LLP", "Harborlight Associates LLC",
    ]


# ============================================================================
# STAFF
# ============================================================================
def generate_staff():
    roles = [
        ("Managing Partner", 1, 2800, ["Tax", "Advisory"]),
        ("Partner", 3, 2500, ["Tax", "Audit", "Advisory"]),
        ("Senior Manager", 3, 2200, ["Tax", "Audit"]),
        ("Manager", 4, 2000, ["Tax", "Audit", "Bookkeeping"]),
        ("Senior Accountant", 6, 1850, ["Tax", "Audit", "Bookkeeping"]),
        ("Staff Accountant", 8, 1600, ["Tax", "Bookkeeping"]),
    ]
    rates = {"Managing Partner": 550, "Partner": 450, "Senior Manager": 350,
             "Manager": 275, "Senior Accountant": 200, "Staff Accountant": 140}
    staff, sid = [], 1
    for role, count, hrs, specs in roles:
        for _ in range(count):
            name = fake.name()
            e = name.lower().replace(" ", ".").replace(",", "").replace("'", "")
            staff.append({
                "staff_id": f"S{sid:03d}", "name": name,
                "email": f"{e}@{FIRM_DOMAIN}", "role": role,
                "annual_hours_target": hrs, "specialty": random.choice(specs),
                "hire_date": fake.date_between(start_date="-20y", end_date="-6m").isoformat(),
                "billable_rate": rates[role],
            })
            sid += 1
    return staff


# ============================================================================
# CLIENTS (raw CRM — no predictions)
# ============================================================================
ENTITY_MIX = [
    ("Individual HNW",     15, "1040"),
    ("Sole Proprietor",    15, "1040 + Sch C"),
    ("Single-Member LLC",  10, "1040 + Sch C"),
    ("Partnership / LLC",  15, "1065"),
    ("S-Corporation",      20, "1120-S"),
    ("C-Corporation",      10, "1120"),
    ("Non-Profit",          5, "990"),
    ("Trust / Estate",      5, "1041"),
    ("Expat Individual",    5, "1040 + 2555"),
]
INDUSTRIES = [
    "Real Estate", "Construction", "Professional Services", "Technology / SaaS",
    "Manufacturing", "Restaurant / Hospitality", "Healthcare",
    "Retail / E-commerce", "Agriculture", "Financial Services",
    "Logistics & Transportation", "Media / Entertainment",
    "Cannabis", "Auto Dealership",
]
REVENUE_RANGES = {
    "Individual HNW": (500_000, 5_000_000),
    "Sole Proprietor": (50_000, 500_000),
    "Single-Member LLC": (100_000, 1_500_000),
    "Partnership / LLC": (500_000, 25_000_000),
    "S-Corporation": (1_000_000, 50_000_000),
    "C-Corporation": (5_000_000, 400_000_000),
    "Non-Profit": (250_000, 15_000_000),
    "Trust / Estate": (100_000, 20_000_000),
    "Expat Individual": (200_000, 2_000_000),
}


# Engagement billing rate by entity complexity ($/hr)
_ENTITY_RATE = {
    "Individual HNW": 275, "Sole Proprietor": 200, "Single-Member LLC": 200,
    "Partnership / LLC": 300, "S-Corporation": 300, "C-Corporation": 400,
    "Non-Profit": 250, "Trust / Estate": 275, "Expat Individual": 275,
}


def _engagement_rate(entity_type: str) -> float:
    base = _ENTITY_RATE.get(entity_type, 250)
    # ±15% variance so each client has a realistic negotiated rate
    return round(base * random.uniform(0.85, 1.15), 2)


def _ytd_revenue(annual_revenue: int) -> int:
    # Partial-year figure (through ~mid-March of a 12-month cycle ≈ 20.5%)
    seasonal = random.uniform(0.17, 0.24)
    return int(annual_revenue * seasonal)


def _ytd_expenses(annual_revenue: int) -> int:
    expense_ratio = random.uniform(0.60, 0.85)
    seasonal = random.uniform(0.17, 0.24)
    return int(annual_revenue * expense_ratio * seasonal)


def generate_clients(edgar, staff, n=N_CLIENTS):
    types = [t for t, _, _ in ENTITY_MIX]
    weights = [w for _, w, _ in ENTITY_MIX]
    forms = {t: f for t, _, f in ENTITY_MIX}
    partner_ids = [s["staff_id"] for s in staff if "Partner" in s["role"]]
    manager_ids = [s["staff_id"] for s in staff if "Manager" in s["role"]]
    preparer_ids = [s["staff_id"] for s in staff
                    if s["role"] in ("Senior Accountant", "Staff Accountant", "Manager")]
    clients = []
    used = set()
    pool = list(edgar)

    for i in range(n):
        et = random.choices(types, weights=weights)[0]
        if et in ("Individual HNW", "Expat Individual"):
            name = fake.name()
        elif et == "Trust / Estate":
            name = f"The {fake.last_name()} Family Trust"
        elif et == "Sole Proprietor":
            name = random.choice([
                f"{fake.last_name()} Consulting", f"{fake.last_name()} & Associates",
                f"{fake.first_name()} {fake.last_name()} DDS",
                f"{fake.last_name()} Photography", f"{fake.last_name()} Design Studio",
            ])
        elif et == "Non-Profit":
            name = random.choice([
                f"{fake.city()} Community Foundation",
                f"{fake.last_name()} Family Foundation",
                f"Friends of {fake.city()} {random.choice(['Arts','Parks','Youth','Education'])}",
                f"{fake.city()} {random.choice(['Literacy','Housing','Health'])} Initiative",
            ])
        else:
            name = pool.pop() if pool else fake.company()
            while name in used:
                name = pool.pop() if pool else fake.company()
            used.add(name)

        lo, hi = REVENUE_RANGES[et]
        rev = random.randint(lo, hi)
        fee_pct = random.uniform(0.003, 0.012) if rev < 1_000_000 else random.uniform(0.0008, 0.004)
        fee = max(round(rev * fee_pct, -2), 1500)
        fc, lc = fake.first_name(), fake.last_name()

        # Client-intrinsic responsiveness (a behavioral trait — not a prediction)
        # determined once per client and used consistently across data types
        responsiveness = random.random()

        clients.append({
            "client_id": f"C{i+1:04d}",
            "name": name,
            "entity_type": et,
            "primary_form": forms[et],
            "also_files_1040": et in ("S-Corporation", "Partnership / LLC",
                                      "Single-Member LLC", "Sole Proprietor"),
            "industry": random.choice(INDUSTRIES),
            "annual_revenue": rev,
            "fye": random.choice(["12/31", "12/31", "12/31", "6/30", "9/30"]),
            "state": fake.state_abbr(),
            "city": fake.city(),
            "address": fake.street_address(),
            "zip": fake.zipcode(),
            "ein": fake_ein() if et not in ("Individual HNW", "Expat Individual", "Trust / Estate") else None,
            "primary_contact_name": f"{fc} {lc}",
            "primary_contact_title": random.choice([
                "CEO", "CFO", "Controller", "Owner", "Managing Partner",
                "Finance Director", "Bookkeeper", "Executive Director",
            ]),
            "email": f"{fc.lower()}.{lc.lower()}@{fake.domain_name()}",
            "phone": fake.phone_number(),
            "client_since": fake.date_between(start_date="-18y", end_date="-1y").isoformat(),
            "annual_fee": fee,
            "engagement_partner": random.choice(partner_ids),
            "relationship_manager": random.choice(manager_ids),
            "preparer": random.choice(preparer_ids),
            "services": sorted(random.sample(
                ["Tax Prep", "Tax Planning", "Audit", "Advisory", "Bookkeeping",
                 "Outsourced CFO", "R&D Credit Study", "State & Local Tax"],
                k=random.randint(1, 4))),
            "portal_access": random.choice([True, True, True, False]),
            "preferred_comm": random.choice(["email", "email", "phone", "portal"]),
            # Gap 6: budgeted hours + billing rate per engagement
            "engagement_billing_rate": _engagement_rate(et),
            "budgeted_hours": round(fee / _engagement_rate(et), 1),
            # Gap 1: YTD financial snapshot (AR side)
            "ytd_revenue": _ytd_revenue(rev),
            "ytd_expenses": _ytd_expenses(rev),
            "_responsiveness": responsiveness,  # internal knob, stripped before save
        })
    return clients


# ============================================================================
# TAX FORM JSONs — generated FIRST so everything else can reference them
# ============================================================================
EMPLOYER_POOL = []

def employer_pool():
    global EMPLOYER_POOL
    if not EMPLOYER_POOL:
        names = [
            "Atlas Consulting Group Inc", "Pinnacle Technologies Inc",
            "Meridian Financial Services LLC", "Northwind Logistics Corp",
            "Cascade Medical Systems Inc", "Bluewater Holdings LLC",
            "Redstone Industries Inc", "Lakeside Publishing Co",
            "Summit Research Laboratories", "Horizon Software Group Inc",
            "Sterling & Main Capital LLC", "Greenfield Ventures Inc",
            "Crossroads Media Group", "Heritage Manufacturing Co",
            "Evergreen Pharmaceuticals Inc", "Mapletree Automotive Group",
            "Silverline Communications Inc", "Ironbridge Engineering LLC",
            "Copperfield Retail Holdings", "Westwind Aviation Services",
        ]
        EMPLOYER_POOL = [{
            "name": n, "ein": fake_ein(),
            "address": fake.street_address(), "city": fake.city(),
            "state": fake.state_abbr(), "zip": fake.zipcode(),
        } for n in names]
    return EMPLOYER_POOL


def build_w2(recipient_name, client, employer, year, wages):
    ss_base = {2023: 160200, 2024: 168600}.get(year, 168600)
    ss_wages = min(wages, ss_base)
    fed_wh = round(wages * random.uniform(0.14, 0.24), 2)
    state_wh = round(wages * random.uniform(0.03, 0.09), 2)
    box12 = [{"code": "D", "label": "401(k) elective deferral",
              "amount": round(random.randint(4000, 23000), 2)}]
    if random.random() < 0.4:
        box12.append({"code": "W", "label": "HSA contributions",
                      "amount": round(random.randint(1000, 4150), 2)})
    return {
        "form": "W-2", "tax_year": year,
        "control_number": f"{random.randint(100000,999999)}-{random.randint(10,99)}",
        "employer": employer,
        "employee": {
            "name": recipient_name, "ssn": fake_ssn(),
            "address": client["address"], "city": client["city"],
            "state": client["state"], "zip": client["zip"],
        },
        "box_1_wages_tips_other_comp": round(wages, 2),
        "box_2_federal_income_tax_withheld": fed_wh,
        "box_3_social_security_wages": round(ss_wages, 2),
        "box_4_social_security_tax_withheld": round(ss_wages * 0.062, 2),
        "box_5_medicare_wages_tips": round(wages, 2),
        "box_6_medicare_tax_withheld": round(wages * 0.0145, 2),
        "box_12_codes": box12,
        "box_13": {"statutory_employee": False, "retirement_plan": True,
                   "third_party_sick_pay": False},
        "box_14_other": [],
        "box_15_state": client["state"],
        "box_15_state_employer_id": str(random.randint(10000000, 99999999)),
        "box_16_state_wages": round(wages, 2),
        "box_17_state_income_tax": state_wh,
        "_meta": {"client_id": client["client_id"], "source": "synthetic"},
    }


def generate_w2_forms(clients, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    for c in clients:
        et = c["entity_type"]
        for year in PRIOR_TAX_YEARS:
            w2s = []

            if et == "Individual HNW" and random.random() < 0.6:
                emp = random.choice(employer_pool())
                w2s.append(build_w2(c["name"], c, emp, year, random.randint(95_000, 450_000)))

            elif et == "Expat Individual":
                emp = random.choice(employer_pool())
                w = build_w2(c["name"], c, emp, year, random.randint(120_000, 300_000))
                w["box_14_other"].append({"label": "Foreign Assignment Allowance",
                                          "amount": round(w["box_1_wages_tips_other_comp"] * 0.15, 2)})
                w2s.append(w)

            elif et == "S-Corporation":
                self_emp = {"name": c["name"], "ein": c["ein"],
                            "address": c["address"], "city": c["city"],
                            "state": c["state"], "zip": c["zip"]}
                w2s.append(build_w2(c["primary_contact_name"], c, self_emp, year,
                                    random.randint(75_000, 240_000)))

            elif et == "C-Corporation":
                self_emp = {"name": c["name"], "ein": c["ein"],
                            "address": c["address"], "city": c["city"],
                            "state": c["state"], "zip": c["zip"]}
                w2s.append(build_w2(c["primary_contact_name"], c, self_emp, year,
                                    random.randint(200_000, 950_000)))

            for idx, w in enumerate(w2s, 1):
                fn = f"w2_{c['client_id']}_{year}_{idx}.json"
                (out_dir / fn).write_text(json.dumps(w, indent=2))
                manifest.append({
                    "file": f"tax_forms/w2/{fn}",
                    "client_id": c["client_id"], "tax_year": year,
                    "employer_name": w["employer"]["name"],
                    "wages": w["box_1_wages_tips_other_comp"],
                })
    return manifest


def generate_1099_forms(clients, base_dir):
    nec = base_dir / "1099_nec"; nec.mkdir(parents=True, exist_ok=True)
    intd = base_dir / "1099_int"; intd.mkdir(parents=True, exist_ok=True)
    divd = base_dir / "1099_div"; divd.mkdir(parents=True, exist_ok=True)
    miscd = base_dir / "1099_misc"; miscd.mkdir(parents=True, exist_ok=True)
    manifest = []

    for c in clients:
        et = c["entity_type"]
        for year in PRIOR_TAX_YEARS:
            recipient = {
                "name": c["name"] if et in ("Individual HNW", "Expat Individual") else c["primary_contact_name"],
                "tin": fake_ssn() if et in ("Individual HNW", "Sole Proprietor",
                                            "Expat Individual", "Trust / Estate") else fake_ein(),
                "address": c["address"], "city": c["city"],
                "state": c["state"], "zip": c["zip"],
            }

            # 1099-NEC: sole props & SMLLCs get many
            if et in ("Sole Proprietor", "Single-Member LLC"):
                forms = []
                for _ in range(random.randint(3, 8)):
                    p = random.choice(employer_pool())
                    amt = round(random.uniform(1500, 80000), 2)
                    forms.append({
                        "form": "1099-NEC", "tax_year": year,
                        "payer": p, "recipient": recipient,
                        "account_number": str(random.randint(10000, 99999)),
                        "box_1_nonemployee_compensation": amt,
                        "box_4_federal_income_tax_withheld": 0.0,
                        "box_5_state_tax_withheld": 0.0,
                        "box_6_state": p["state"],
                        "box_7_state_income": amt,
                        "_meta": {"client_id": c["client_id"]},
                    })
                fn = f"1099nec_{c['client_id']}_{year}.json"
                (nec / fn).write_text(json.dumps({
                    "client_id": c["client_id"], "tax_year": year,
                    "count": len(forms), "forms": forms,
                    "total_nonemployee_compensation": round(sum(f["box_1_nonemployee_compensation"] for f in forms), 2),
                }, indent=2))
                manifest.append({
                    "file": f"tax_forms/1099_nec/{fn}",
                    "client_id": c["client_id"], "tax_year": year,
                    "form_count": len(forms),
                })

            # 1099-INT: HNW, trusts, expats, some entities
            if (et in ("Individual HNW", "Expat Individual", "Trust / Estate") or
                    (et in ("S-Corporation", "Partnership / LLC", "C-Corporation") and random.random() < 0.4)):
                forms = []
                for _ in range(random.randint(1, 4)):
                    p = random.choice(employer_pool())
                    forms.append({
                        "form": "1099-INT", "tax_year": year,
                        "payer": p, "recipient": recipient,
                        "box_1_interest_income": round(random.uniform(50, 8500), 2),
                        "box_2_early_withdrawal_penalty": 0.0,
                        "box_3_interest_on_us_treasury": round(random.uniform(0, 1200), 2) if random.random() < 0.3 else 0.0,
                        "box_4_federal_income_tax_withheld": 0.0,
                        "box_8_tax_exempt_interest": round(random.uniform(0, 2000), 2) if random.random() < 0.25 else 0.0,
                        "_meta": {"client_id": c["client_id"]},
                    })
                fn = f"1099int_{c['client_id']}_{year}.json"
                (intd / fn).write_text(json.dumps({
                    "client_id": c["client_id"], "tax_year": year,
                    "count": len(forms), "forms": forms,
                }, indent=2))
                manifest.append({
                    "file": f"tax_forms/1099_int/{fn}",
                    "client_id": c["client_id"], "tax_year": year,
                    "form_count": len(forms),
                })

            # 1099-DIV: HNW, trusts, some C-Corps
            if (et in ("Individual HNW", "Trust / Estate") or
                    (et == "C-Corporation" and random.random() < 0.3)):
                forms = []
                for _ in range(random.randint(1, 5)):
                    p = random.choice(employer_pool())
                    ord_div = round(random.uniform(200, 15000), 2)
                    forms.append({
                        "form": "1099-DIV", "tax_year": year,
                        "payer": p, "recipient": recipient,
                        "box_1a_total_ordinary_dividends": ord_div,
                        "box_1b_qualified_dividends": round(ord_div * random.uniform(0.5, 0.95), 2),
                        "box_2a_total_capital_gain_distribution": round(random.uniform(0, 3000), 2),
                        "box_3_nondividend_distributions": round(random.uniform(0, 500), 2) if random.random() < 0.2 else 0.0,
                        "box_4_federal_income_tax_withheld": 0.0,
                        "box_5_section_199A_dividends": round(ord_div * 0.05, 2),
                        "box_7_foreign_tax_paid": round(random.uniform(0, 300), 2) if random.random() < 0.15 else 0.0,
                        "_meta": {"client_id": c["client_id"]},
                    })
                fn = f"1099div_{c['client_id']}_{year}.json"
                (divd / fn).write_text(json.dumps({
                    "client_id": c["client_id"], "tax_year": year,
                    "count": len(forms), "forms": forms,
                }, indent=2))
                manifest.append({
                    "file": f"tax_forms/1099_div/{fn}",
                    "client_id": c["client_id"], "tax_year": year,
                    "form_count": len(forms),
                })

            # 1099-MISC: trusts and HNW with rental/royalty income
            if et in ("Trust / Estate", "Individual HNW") and random.random() < 0.35:
                forms = []
                for _ in range(random.randint(1, 2)):
                    p = random.choice(employer_pool())
                    forms.append({
                        "form": "1099-MISC", "tax_year": year,
                        "payer": p, "recipient": recipient,
                        "box_1_rents": round(random.uniform(12000, 90000), 2) if random.random() < 0.5 else 0.0,
                        "box_2_royalties": round(random.uniform(500, 15000), 2) if random.random() < 0.2 else 0.0,
                        "box_3_other_income": round(random.uniform(0, 5000), 2) if random.random() < 0.15 else 0.0,
                        "box_4_federal_income_tax_withheld": 0.0,
                        "box_8_substitute_payments_in_lieu_of_dividends": 0.0,
                        "box_10_gross_proceeds_to_attorney": 0.0,
                        "_meta": {"client_id": c["client_id"]},
                    })
                fn = f"1099misc_{c['client_id']}_{year}.json"
                (miscd / fn).write_text(json.dumps({
                    "client_id": c["client_id"], "tax_year": year,
                    "count": len(forms), "forms": forms,
                }, indent=2))
                manifest.append({
                    "file": f"tax_forms/1099_misc/{fn}",
                    "client_id": c["client_id"], "tax_year": year,
                    "form_count": len(forms),
                })
    return manifest


def random_partition(n):
    """n floats summing to 1.0 — ownership percentages."""
    raw = [random.random() for _ in range(n)]
    s = sum(raw)
    pcts = [round(r / s, 4) for r in raw]
    pcts[0] += round(1.0 - sum(pcts), 4)
    return pcts


def generate_1120s_filings(clients, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    for c in [x for x in clients if x["entity_type"] == "S-Corporation"]:
        n_sh = random.choices([1, 2, 3, 4, 5], weights=[35, 30, 15, 12, 8])[0]
        pcts = random_partition(n_sh)
        shareholders = []
        for i, pct in enumerate(pcts):
            nm = c["primary_contact_name"] if i == 0 else fake.name()
            shareholders.append({
                "name": nm, "ssn": fake_ssn(),
                "ownership_pct": round(pct, 4),
                "shares_held": int(round(pct * 1000)),
                "address": f"{fake.street_address()}, {fake.city()}, {fake.state_abbr()} {fake.zipcode()}",
            })

        for year in PRIOR_TAX_YEARS:
            revenue = random.randint(1_000_000, 25_000_000)
            expenses = int(revenue * random.uniform(0.70, 0.92))
            ord_income = revenue - expenses
            interest = random.randint(500, 15_000)
            dividends = random.randint(0, 8_000)
            ltcg = random.randint(0, 50_000)
            sec179 = random.randint(0, min(1_160_000, max(0, int(ord_income * 0.1))))
            charitable = random.randint(0, 20_000)

            k1s = []
            for sh in shareholders:
                p = sh["ownership_pct"]
                k1s.append({
                    "form": "Schedule K-1 (1120-S)", "tax_year": year,
                    "corporation": {"name": c["name"], "ein": c["ein"]},
                    "shareholder": sh,
                    "box_1_ordinary_business_income_loss": round(ord_income * p, 2),
                    "box_2_net_rental_real_estate_income_loss": 0.0,
                    "box_4_interest_income": round(interest * p, 2),
                    "box_5a_ordinary_dividends": round(dividends * p, 2),
                    "box_5b_qualified_dividends": round(dividends * p * 0.9, 2),
                    "box_8a_net_long_term_capital_gain": round(ltcg * p, 2),
                    "box_10_net_section_1231_gain_loss": 0.0,
                    "box_11_section_179_deduction": round(sec179 * p, 2),
                    "box_12_other_deductions": {
                        "A_cash_contributions": round(charitable * p, 2)
                    },
                    "box_16_items_affecting_shareholder_basis": {
                        "D_distributions": round(random.uniform(0, max(0, ord_income * p * 0.6)), 2)
                    },
                    "box_17_other_information": {
                        "V_section_199A_info": {
                            "qbi": round(ord_income * p, 2),
                            "w2_wages": round(expenses * 0.25 * p, 2),
                            "uba_of_qualified_property": round(expenses * 0.4 * p, 2),
                        }
                    },
                })

            filing = {
                "form": "1120-S", "tax_year": year,
                "filed_date": fake.date_between(
                    start_date=date(year + 1, 3, 1),
                    end_date=date(year + 1, 9, 15)).isoformat(),
                "corporation": {
                    "name": c["name"], "ein": c["ein"],
                    "address": c["address"], "city": c["city"],
                    "state": c["state"], "zip": c["zip"],
                    "date_incorporated": fake.date_between(start_date="-25y", end_date="-3y").isoformat(),
                    "s_election_effective": fake.date_between(start_date="-20y", end_date="-3y").isoformat(),
                    "business_activity_code": random.choice(["541990", "238210", "722511", "561320", "541511"]),
                    "total_assets": random.randint(500_000, 10_000_000),
                    "number_of_shareholders": n_sh,
                },
                "income": {
                    "gross_receipts_or_sales": revenue,
                    "returns_and_allowances": int(revenue * 0.02),
                    "cost_of_goods_sold": int(expenses * 0.6),
                    "gross_profit": revenue - int(expenses * 0.6),
                },
                "deductions": {
                    "compensation_of_officers": int(expenses * 0.15),
                    "salaries_and_wages": int(expenses * 0.25),
                    "repairs_and_maintenance": int(expenses * 0.03),
                    "rents": int(expenses * 0.08),
                    "taxes_and_licenses": int(expenses * 0.04),
                    "interest": int(expenses * 0.02),
                    "depreciation": int(expenses * 0.05),
                    "advertising": int(expenses * 0.03),
                    "other_deductions": int(expenses * 0.35),
                },
                "ordinary_business_income": ord_income,
                "separately_stated_items": {
                    "interest_income": interest, "dividends": dividends,
                    "net_long_term_capital_gain": ltcg,
                    "section_179_deduction": sec179,
                    "charitable_contributions": charitable,
                },
                "shareholders_and_k1s": k1s,
                "_meta": {"client_id": c["client_id"], "source": "synthetic"},
            }

            fn = f"1120s_{c['client_id']}_{year}.json"
            (out_dir / fn).write_text(json.dumps(filing, indent=2))
            manifest.append({
                "file": f"tax_forms/1120s/{fn}",
                "client_id": c["client_id"], "tax_year": year,
                "revenue": revenue, "ordinary_business_income": ord_income,
                "shareholder_count": n_sh,
            })
    return manifest


def generate_1065_filings(clients, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    for c in [x for x in clients if x["entity_type"] == "Partnership / LLC"]:
        n_p = random.choices([2, 3, 4, 5, 7, 10], weights=[30, 25, 15, 15, 10, 5])[0]
        pcts = random_partition(n_p)
        partners = []
        for i, pct in enumerate(pcts):
            if i == 0:
                nm = c["primary_contact_name"]
            else:
                nm = fake.name() if random.random() < 0.7 else fake.company()
            is_ent = any(s in nm for s in [" Inc", " LLC", " LP", " Corp"])
            partners.append({
                "name": nm,
                "tin": fake_ein() if is_ent else fake_ssn(),
                "partner_type": "entity" if is_ent else "individual",
                "address": f"{fake.street_address()}, {fake.city()}, {fake.state_abbr()} {fake.zipcode()}",
                "partner_classification": random.choice(["general", "limited", "LLC member"]),
                "profit_sharing_pct": round(pct, 4),
                "loss_sharing_pct": round(pct, 4),
                "capital_ownership_pct": round(pct, 4),
            })

        for year in PRIOR_TAX_YEARS:
            revenue = random.randint(500_000, 20_000_000)
            expenses = int(revenue * random.uniform(0.68, 0.91))
            ord_income = revenue - expenses
            interest = random.randint(200, 10_000)
            dividends = random.randint(0, 5_000)
            ltcg = random.randint(0, 40_000)
            rental = random.randint(0, 30_000) if random.random() < 0.3 else 0
            sec179 = random.randint(0, min(1_160_000, max(0, int(ord_income * 0.1))))
            charitable = random.randint(0, 15_000)
            gp = random.randint(0, 200_000) if random.random() < 0.5 else 0

            k1s = []
            for idx, p in enumerate(partners):
                pct = p["profit_sharing_pct"]
                beg = random.randint(10_000, 500_000)
                contrib = random.randint(0, 50_000) if random.random() < 0.2 else 0
                gp_share = gp if idx == 0 else 0
                withdrawals = int(max(0, ord_income) * pct * random.uniform(0.3, 0.8))
                end_cap = beg + contrib + int(ord_income * pct) - withdrawals

                k1s.append({
                    "form": "Schedule K-1 (1065)", "tax_year": year,
                    "partnership": {"name": c["name"], "ein": c["ein"]},
                    "partner": p,
                    "box_1_ordinary_business_income_loss": round(ord_income * pct, 2),
                    "box_2_net_rental_real_estate_income_loss": round(rental * pct, 2),
                    "box_4_guaranteed_payments_for_services": round(gp_share, 2),
                    "box_5_interest_income": round(interest * pct, 2),
                    "box_6a_ordinary_dividends": round(dividends * pct, 2),
                    "box_6b_qualified_dividends": round(dividends * pct * 0.9, 2),
                    "box_9a_net_long_term_capital_gain_loss": round(ltcg * pct, 2),
                    "box_10_net_section_1231_gain_loss": 0.0,
                    "box_12_section_179_deduction": round(sec179 * pct, 2),
                    "box_13_other_deductions": {
                        "A_cash_contributions": round(charitable * pct, 2)
                    },
                    "box_14_self_employment_earnings_loss": {
                        "A_net_earnings_from_self_employment":
                            round((ord_income + gp_share) * pct, 2) if p["partner_type"] == "individual" else 0.0,
                    },
                    "box_19_distributions": {
                        "A_cash_and_marketable_securities": round(withdrawals, 2)
                    },
                    "box_20_other_information": {
                        "Z_section_199A_info": {
                            "qbi": round(ord_income * pct, 2),
                            "w2_wages": round(expenses * 0.22 * pct, 2),
                        }
                    },
                    "capital_account_analysis": {
                        "beginning_capital": beg,
                        "capital_contributed": contrib,
                        "current_year_net_income_loss": round(ord_income * pct, 2),
                        "withdrawals_and_distributions": -withdrawals,
                        "ending_capital": end_cap,
                    },
                })

            filing = {
                "form": "1065", "tax_year": year,
                "filed_date": fake.date_between(
                    start_date=date(year + 1, 3, 1),
                    end_date=date(year + 1, 9, 15)).isoformat(),
                "partnership": {
                    "name": c["name"], "ein": c["ein"],
                    "address": c["address"], "city": c["city"],
                    "state": c["state"], "zip": c["zip"],
                    "date_business_started": fake.date_between(start_date="-25y", end_date="-2y").isoformat(),
                    "business_activity_code": random.choice(["236220", "541330", "531110", "722410", "541512"]),
                    "total_assets": random.randint(400_000, 8_000_000),
                    "number_of_partners": n_p,
                },
                "income": {
                    "gross_receipts_or_sales": revenue,
                    "returns_and_allowances": int(revenue * 0.015),
                    "cost_of_goods_sold": int(expenses * 0.55),
                    "gross_profit": revenue - int(expenses * 0.55),
                },
                "deductions": {
                    "salaries_and_wages": int(expenses * 0.22),
                    "guaranteed_payments_to_partners": gp,
                    "repairs_and_maintenance": int(expenses * 0.03),
                    "rent": int(expenses * 0.09),
                    "taxes_and_licenses": int(expenses * 0.04),
                    "interest": int(expenses * 0.025),
                    "depreciation": int(expenses * 0.05),
                    "other_deductions": int(expenses * 0.40),
                },
                "ordinary_business_income": ord_income,
                "separately_stated_items": {
                    "interest_income": interest, "dividends": dividends,
                    "net_long_term_capital_gain": ltcg,
                    "net_rental_real_estate_income": rental,
                    "section_179_deduction": sec179,
                    "charitable_contributions": charitable,
                },
                "partners_and_k1s": k1s,
                "_meta": {"client_id": c["client_id"], "source": "synthetic"},
            }

            fn = f"1065_{c['client_id']}_{year}.json"
            (out_dir / fn).write_text(json.dumps(filing, indent=2))
            manifest.append({
                "file": f"tax_forms/1065/{fn}",
                "client_id": c["client_id"], "tax_year": year,
                "revenue": revenue, "ordinary_business_income": ord_income,
                "partner_count": n_p,
            })
    return manifest


# ============================================================================
# DOCUMENT RECEIPT HISTORY — references tax forms where applicable
# ============================================================================
# Each entity type has a list of (document_type, can_reference_tax_form)
DOCS_PER_ENTITY = {
    "Individual HNW": [
        ("Prior Year Return", None),
        ("W-2", "w2"),
        ("1099-INT", "1099_int"),
        ("1099-DIV", "1099_div"),
        ("1099-B", None),
        ("1098 Mortgage Interest", None),
        ("Charitable Contribution Summary", None),
        ("K-1 Received", None),
    ],
    "Sole Proprietor": [
        ("Prior Year Return", None),
        ("Business Bank Statements", None),
        ("Business Credit Card Statements", None),
        ("1099-NEC Received", "1099_nec"),
        ("1099-K Received", None),
        ("Expense Receipts Summary", None),
        ("Vehicle Mileage Log", None),
        ("Health Insurance Premiums", None),
    ],
    "Single-Member LLC": [
        ("Prior Year Return", None),
        ("Business Bank Statements", None),
        ("P&L Summary", None),
        ("1099-NEC Received", "1099_nec"),
        ("Asset Purchase Records", None),
    ],
    "Partnership / LLC": [
        ("Prior Year Return (1065)", "1065"),
        ("P&L Statement", None),
        ("Year-End Balance Sheet", None),
        ("Trial Balance", None),
        ("Business Bank Statements", None),
        ("Partner Capital Records", None),
        ("Partner Distribution Records", None),
        ("Fixed Asset Schedule", None),
        ("Loan Statements", None),
        ("Payroll Summary", None),
        ("1099s Issued", None),
    ],
    "S-Corporation": [
        ("Prior Year Return (1120-S)", "1120s"),
        ("P&L Statement", None),
        ("Year-End Balance Sheet", None),
        ("Trial Balance", None),
        ("Shareholder Basis Records", None),
        ("Distribution Records", None),
        ("Payroll Summary (941s)", None),
        ("Business Bank Statements", None),
        ("Fixed Asset Schedule", None),
        ("Owner W-2", "w2"),
        ("Shareholder Health Insurance", None),
        ("1099s Issued", None),
    ],
    "C-Corporation": [
        ("Prior Year Return", None),
        ("Audited Financial Statements", None),
        ("Trial Balance", None),
        ("GL Detail", None),
        ("Depreciation Schedule", None),
        ("State Apportionment Data", None),
        ("Tax Provision Workpapers", None),
        ("M-1 Adjustments", None),
        ("Executive W-2", "w2"),
    ],
    "Non-Profit": [
        ("Prior Year 990", None),
        ("Audited Financials", None),
        ("Functional Expense Breakdown", None),
        ("Board Meeting Minutes", None),
        ("Donor Acknowledgment Records", None),
        ("Officer Compensation Records", None),
    ],
    "Trust / Estate": [
        ("Prior Year 1041", None),
        ("Trust Instrument", None),
        ("Investment Statements", None),
        ("1099-INT", "1099_int"),
        ("1099-DIV", "1099_div"),
        ("1099-MISC", "1099_misc"),
        ("Beneficiary Distribution Records", None),
        ("Fiduciary Fee Records", None),
    ],
    "Expat Individual": [
        ("Prior Year Return", None),
        ("Foreign Earned Income Statement", None),
        ("W-2 (US Employer)", "w2"),
        ("Foreign Bank Account List", None),
        ("Days-in-Country Log", None),
        ("Host-Country Tax Return", None),
    ],
}

INTAKE_CHANNELS = ["portal upload", "portal upload", "portal upload",
                   "email attachment", "email attachment", "in-person drop-off"]

# Standard firm deadlines: when the firm expects the client to submit each doc
# These are relative to the tax year (year+1 = filing season)
_DOC_EXPECTED_MONTH_DAY = {
    "W-2": (1, 31),           # IRS W-2 deadline
    "1099-INT": (1, 31),
    "1099-DIV": (1, 31),
    "1099-NEC Received": (1, 31),
    "1099-K Received": (1, 31),
    "1099-B": (2, 15),
    "1099-MISC": (1, 31),
    "Owner W-2": (1, 31),
    "Executive W-2": (1, 31),
    "Prior Year Return": (2, 15),
    "Prior Year Return (1065)": (2, 15),
    "Prior Year Return (1120-S)": (2, 15),
    "Prior Year 990": (2, 15),
    "Prior Year 1041": (2, 15),
    "1098 Mortgage Interest": (2, 10),
}
_DOC_EXPECTED_DEFAULT = (3, 1)  # most other docs: firm requests by March 1


def _expected_date(doc_type: str, tax_year: int) -> date:
    m, d = _DOC_EXPECTED_MONTH_DAY.get(doc_type, _DOC_EXPECTED_DEFAULT)
    return date(tax_year + 1, m, d)


def generate_document_receipt_history(clients, tax_index):
    """Past documents clients HAVE sent. Where applicable, links to the actual
    tax form JSON file that was received."""
    # Build lookup: (client_id, year, form_type) -> [file paths]
    lookup = {}
    for form_type in ("w2", "1099_nec", "1099_int", "1099_div", "1099_misc",
                      "1120s", "1065"):
        for entry in tax_index.get(form_type, []):
            key = (entry["client_id"], entry["tax_year"], form_type)
            lookup.setdefault(key, []).append(entry["file"])

    history = []
    hid = 1

    for c in clients:
        doc_types = DOCS_PER_ENTITY.get(c["entity_type"], DOCS_PER_ENTITY["Individual HNW"])

        # --- Prior years: complete submission on file ---
        for year in PRIOR_TAX_YEARS:
            season_start = date(year + 1, 1, 15)
            season_end = date(year + 1, 9, 30)
            for doc_type, form_link in doc_types:
                received = fake.date_between(start_date=season_start, end_date=season_end)
                linked = lookup.get((c["client_id"], year, form_link), []) if form_link else []
                history.append({
                    "receipt_id": f"DR{hid:07d}",
                    "client_id": c["client_id"],
                    "client_name": c["name"],
                    "tax_year": year,
                    "for_form": c["primary_form"],
                    "document_type": doc_type,
                    "expected_date": _expected_date(doc_type, year).isoformat(),
                    "received_date": received.isoformat(),
                    "received_via": random.choice(INTAKE_CHANNELS),
                    "logged_by_staff_id": c["preparer"],
                    "pages": random.randint(1, 12) if ("Statement" in doc_type or "Return" in doc_type) else random.randint(1, 3),
                    "linked_tax_form_files": linked,  # THE CORRELATION
                })
                hid += 1

        # --- Current year: partial based on responsiveness ---
        # (No tax form files yet for TY2025 — that's the whole point; clients are still sending)
        r = c["_responsiveness"]
        if r > 0.75:
            n_recv = random.randint(max(1, len(doc_types) - 3), len(doc_types))
        elif r > 0.40:
            n_recv = random.randint(2, max(2, len(doc_types) // 2))
        elif r > 0.15:
            n_recv = random.randint(0, 3)
        else:
            n_recv = 0

        if n_recv > 0:
            season_start = date(CURRENT_TAX_YEAR + 1, 1, 20)
            chosen = random.sample(doc_types, min(n_recv, len(doc_types)))
            for doc_type, _ in chosen:
                received = fake.date_between(start_date=season_start, end_date=TODAY)
                history.append({
                    "receipt_id": f"DR{hid:07d}",
                    "client_id": c["client_id"],
                    "client_name": c["name"],
                    "tax_year": CURRENT_TAX_YEAR,
                    "for_form": c["primary_form"],
                    "document_type": doc_type,
                    "expected_date": _expected_date(doc_type, CURRENT_TAX_YEAR).isoformat(),
                    "received_date": received.isoformat(),
                    "received_via": random.choice(INTAKE_CHANNELS),
                    "logged_by_staff_id": c["preparer"],
                    "pages": random.randint(1, 12) if ("Statement" in doc_type or "Return" in doc_type) else random.randint(1, 3),
                    "linked_tax_form_files": [],  # Current year still in progress
                })
                hid += 1

    history.sort(key=lambda x: x["received_date"])
    return history


# ============================================================================
# WORK LOG — past hours burned; includes document-chasing waste
# ============================================================================
PREP_ACTIVITIES = {
    "1040": ["Document intake & review", "W-2 data entry", "1099 data entry",
             "Draft return", "Partner review", "Client consultation", "E-file"],
    "1040 + Sch C": ["Document intake & review", "Bank statement reconciliation",
                     "Expense categorization", "Schedule C prep", "Draft return",
                     "Partner review", "Client consultation", "E-file"],
    "1040 + 2555": ["Document intake & review", "Foreign income reconciliation",
                    "Days-in-country calculation", "FBAR preparation",
                    "Draft return", "Partner review", "E-file"],
    "1065": ["Trial balance review", "Partner capital reconciliation",
             "Depreciation / fixed assets", "Draft 1065", "Prepare K-1s",
             "State returns", "Partner review", "Release to client / e-file"],
    "1120-S": ["Trial balance review", "Shareholder basis reconciliation",
               "Depreciation / fixed assets", "Draft 1120-S", "Prepare K-1s",
               "State returns", "Partner review", "Release to client / e-file"],
    "1120": ["Financial statement review", "M-1 / M-3 reconciliation",
             "Tax provision (ASC 740)", "State apportionment", "Draft 1120",
             "Partner review", "Release to client / e-file"],
    "990": ["Financial statement review", "Functional expense allocation",
            "Draft 990", "Schedule A/B/O prep", "Partner review", "E-file"],
    "1041": ["Trust accounting review", "Beneficiary K-1 calculations",
             "Draft 1041", "Partner review", "E-file"],
}

ADHOC_ACTIVITIES = [
    "Quarterly estimated tax calculation", "Client email correspondence",
    "Client phone consultation", "IRS notice review & response",
    "State tax notice response", "Year-end tax planning session",
    "Tax projection update", "Entity structure consultation",
    "Payroll tax filing (941)", "Sales tax filing", "Bookkeeping month-end close",
]

CHASING_ACTIVITIES = [
    "Client follow-up: missing documents",
    "Document chasing — phone call to client",
    "Email follow-up: requesting additional records",
    "Manual reminder to client for outstanding items",
    "Reconstructing missing records from bank detail",
    "Drafting PBC (Prepared-By-Client) list for client",
]


def _work(lid, d, c, year, staff, activity, hours, chasing=False):
    return {
        "log_id": f"WL{lid:06d}",
        "date": d.isoformat(),
        "client_id": c["client_id"],
        "client_name": c["name"],
        "tax_year": year,
        "staff_id": staff["staff_id"],
        "staff_name": staff["name"],
        "staff_role": staff["role"],
        "activity": activity,
        "hours": hours,
        "billable_rate": staff["billable_rate"],
        "amount_billed": round(hours * staff["billable_rate"], 2),
        "is_document_chasing": chasing,
    }


def generate_work_log(clients, staff_by_id):
    log, lid = [], 1

    for c in clients:
        activities = PREP_ACTIVITIES.get(c["primary_form"], PREP_ACTIVITIES["1040"])
        prep = staff_by_id[c["preparer"]]
        part = staff_by_id[c["engagement_partner"]]
        mgr = staff_by_id[c["relationship_manager"]]
        r = c["_responsiveness"]

        # TY 2023 prep (Jan-May 2024)
        for act in activities:
            for _ in range(random.randint(1, 3)):
                s = part if "review" in act.lower() else (mgr if random.random() < 0.3 else prep)
                d = fake.date_between(start_date=date(2024, 2, 1), end_date=date(2024, 5, 15))
                log.append(_work(lid, d, c, 2023, s, act, round(random.uniform(0.5, 4.0), 2)))
                lid += 1

        # TY 2024 prep (Jan-May 2025)
        for act in activities:
            for _ in range(random.randint(1, 4)):
                s = part if "review" in act.lower() else (mgr if random.random() < 0.3 else prep)
                d = fake.date_between(start_date=date(2025, 2, 1), end_date=date(2025, 5, 15))
                log.append(_work(lid, d, c, 2024, s, act, round(random.uniform(0.5, 4.5), 2)))
                lid += 1

        # Ad-hoc work (Jun 2024 - Dec 2025)
        for _ in range(random.randint(4, 12)):
            s = random.choice([prep, part, mgr])
            d = fake.date_between(start_date=date(2024, 6, 1), end_date=date(2025, 12, 31))
            log.append(_work(lid, d, c, None, s,
                             random.choice(ADHOC_ACTIVITIES),
                             round(random.uniform(0.25, 3.0), 2)))
            lid += 1

        # Current TY 2025: busy-season work-in-progress hours
        n_wip = random.randint(0, 8) if r > 0.15 else random.randint(0, 2)
        for _ in range(n_wip):
            s = random.choice([prep, prep, mgr])
            d = fake.date_between(start_date=date(2026, 1, 20), end_date=TODAY)
            act = random.choice(activities[:max(3, len(activities) // 2)])
            log.append(_work(lid, d, c, CURRENT_TAX_YEAR, s, act,
                             round(random.uniform(0.25, 4.0), 2)))
            lid += 1

        # DOCUMENT CHASING — the pain point. Inverse of responsiveness.
        # Low-responsiveness clients get MORE chasing entries.
        if r < 0.25:
            n_chasing = random.randint(6, 12)
        elif r < 0.45:
            n_chasing = random.randint(3, 7)
        elif r < 0.75:
            n_chasing = random.randint(1, 4)
        else:
            n_chasing = random.randint(0, 2)

        for _ in range(n_chasing):
            d = fake.date_between(start_date=date(2024, 6, 1), end_date=TODAY)
            ty = 2023 if d < date(2024, 6, 1) else (2024 if d < date(2025, 6, 1) else 2025)
            log.append(_work(lid, d, c, ty, prep,
                             random.choice(CHASING_ACTIVITIES),
                             round(random.uniform(0.25, 1.5), 2),
                             chasing=True))
            lid += 1

    log.sort(key=lambda x: x["date"])
    return log


# ============================================================================
# EMAILS — reference specific documents from receipt history
# ============================================================================
def generate_emails(clients, staff_by_id, receipts):
    """Emails that reference actual documents. For each client we build the
    thread around what they've sent and what the firm has asked for."""
    # Group receipts by (client, tax_year)
    by_cy = {}
    for r in receipts:
        by_cy.setdefault((r["client_id"], r["tax_year"]), []).append(r)

    emails, eid = [], 1

    for c in clients:
        prep = staff_by_id[c["preparer"]]
        is_ind = c["entity_type"] in ("Individual HNW", "Trust / Estate", "Expat Individual")
        sal = c["name"].split()[0] if is_ind else c["primary_contact_name"].split()[0]
        prep_first = prep["name"].split()[0]
        doc_pool = [d for d, _ in DOCS_PER_ENTITY.get(c["entity_type"], DOCS_PER_ENTITY["Individual HNW"])]

        # =====================================================================
        # PAST SEASON THREAD (TY 2024 prep, Feb-Apr 2025) — completed engagement
        # =====================================================================
        past_thread = f"TH{c['client_id']}-2024"
        past_receipts_2024 = sorted(
            by_cy.get((c["client_id"], 2024), []),
            key=lambda x: x["received_date"]
        )
        req_date = fake.date_between(start_date=date(2025, 2, 5), end_date=date(2025, 3, 10))
        asked = random.sample(doc_pool, min(5, len(doc_pool)))

        # 1. Initial request
        emails.append({
            "email_id": f"E{eid:05d}",
            "thread_id": past_thread,
            "client_id": c["client_id"],
            "client_name": c["name"],
            "tax_year_context": 2024,
            "direction": "outbound",
            "from": prep["email"], "from_name": prep["name"],
            "to": c["email"], "to_name": c["primary_contact_name"],
            "date": req_date.isoformat(),
            "subject": f"Tax Year 2024 — Documents needed for your {c['primary_form']}",
            "body": (f"Hi {sal},\n\n"
                     f"To begin your {c['primary_form']} for tax year 2024, please send the following:\n\n"
                     + "\n".join(f"  • {d}" for d in asked) +
                     f"\n\nPortal upload is easiest. Let me know if you have questions.\n\n"
                     f"Best,\n{prep['name']}\n{FIRM_NAME}"),
            "documents_referenced": asked,
            "documents_attached": [],
        })
        eid += 1

        # 2. Client reply — acknowledges sending specific documents
        sent_recently = [r for r in past_receipts_2024
                         if date.fromisoformat(r["received_date"]) <= req_date + timedelta(days=14)]
        reply_date = req_date + timedelta(days=random.randint(2, 10))
        if sent_recently:
            sent_names = [r["document_type"] for r in sent_recently[:4]]
            body = (f"Hi {prep_first},\n\n"
                    f"Uploaded {', '.join(sent_names[:-1])}"
                    f"{' and ' + sent_names[-1] if len(sent_names) > 1 else ''} to the portal. "
                    f"Working on the rest.\n\nThanks,\n{sal}")
            refs = sent_names
        else:
            body = (f"Hi,\n\nSwamped over here. Will try to get these over soon.\n\n{sal}")
            refs = []
        emails.append({
            "email_id": f"E{eid:05d}",
            "thread_id": past_thread,
            "client_id": c["client_id"],
            "client_name": c["name"],
            "tax_year_context": 2024,
            "direction": "inbound",
            "from": c["email"], "from_name": c["primary_contact_name"],
            "to": prep["email"], "to_name": prep["name"],
            "date": reply_date.isoformat(),
            "subject": f"Re: Tax Year 2024 — Documents needed for your {c['primary_form']}",
            "body": body,
            "documents_referenced": refs,
            "documents_attached": refs,
        })
        eid += 1

        # 3. Firm reminders for STILL-MISSING items (past correspondence)
        received_doc_types = {r["document_type"] for r in past_receipts_2024
                              if date.fromisoformat(r["received_date"]) <= req_date + timedelta(days=20)}
        still_missing_at_reminder_time = [d for d in asked if d not in received_doc_types]

        if still_missing_at_reminder_time:
            for r_idx in range(random.randint(1, 3)):
                rem_date = req_date + timedelta(days=12 + r_idx * 9)
                if rem_date > date(2025, 5, 10):
                    break
                emails.append({
                    "email_id": f"E{eid:05d}",
                    "thread_id": past_thread,
                    "client_id": c["client_id"],
                    "client_name": c["name"],
                    "tax_year_context": 2024,
                    "direction": "outbound",
                    "from": prep["email"], "from_name": prep["name"],
                    "to": c["email"], "to_name": c["primary_contact_name"],
                    "date": rem_date.isoformat(),
                    "subject": f"Reminder: Documents needed — TY 2024 {c['primary_form']}",
                    "body": (f"Hi {sal},\n\nFollowing up — we're still waiting on:\n\n"
                             + "\n".join(f"  • {d}" for d in still_missing_at_reminder_time[:4]) +
                             f"\n\nGetting these over by end of week would help us stay on track.\n\n"
                             f"{prep['name']}"),
                    "documents_referenced": still_missing_at_reminder_time[:4],
                    "documents_attached": [],
                })
                eid += 1

        # =====================================================================
        # CURRENT SEASON THREAD (TY 2025 prep, Feb-Mar 2026) — IN PROGRESS
        # =====================================================================
        current_thread = f"TH{c['client_id']}-2025"
        current_receipts = sorted(
            by_cy.get((c["client_id"], CURRENT_TAX_YEAR), []),
            key=lambda x: x["received_date"]
        )
        curr_req_date = fake.date_between(start_date=date(2026, 1, 25), end_date=date(2026, 2, 20))
        curr_asked = random.sample(doc_pool, min(5, len(doc_pool)))

        emails.append({
            "email_id": f"E{eid:05d}",
            "thread_id": current_thread,
            "client_id": c["client_id"],
            "client_name": c["name"],
            "tax_year_context": CURRENT_TAX_YEAR,
            "direction": "outbound",
            "from": prep["email"], "from_name": prep["name"],
            "to": c["email"], "to_name": c["primary_contact_name"],
            "date": curr_req_date.isoformat(),
            "subject": f"Tax Year 2025 — Documents needed for your {c['primary_form']}",
            "body": (f"Hi {sal},\n\n"
                     f"Tax season is underway. For your {c['primary_form']}, please send:\n\n"
                     + "\n".join(f"  • {d}" for d in curr_asked) +
                     f"\n\nThanks,\n{prep['name']}"),
            "documents_referenced": curr_asked,
            "documents_attached": [],
        })
        eid += 1

        # Client reply referencing what they actually sent
        if current_receipts:
            r_date = min(TODAY, curr_req_date + timedelta(days=random.randint(3, 14)))
            if r_date > curr_req_date:
                sent_names = [r["document_type"] for r in current_receipts[:3]]
                body = (f"Hi {prep_first},\n\nUploaded "
                        f"{', '.join(sent_names)} to the portal. "
                        f"Rest coming shortly.\n\n{sal}")
                emails.append({
                    "email_id": f"E{eid:05d}",
                    "thread_id": current_thread,
                    "client_id": c["client_id"],
                    "client_name": c["name"],
                    "tax_year_context": CURRENT_TAX_YEAR,
                    "direction": "inbound",
                    "from": c["email"], "from_name": c["primary_contact_name"],
                    "to": prep["email"], "to_name": prep["name"],
                    "date": r_date.isoformat(),
                    "subject": f"Re: Tax Year 2025 — Documents needed for your {c['primary_form']}",
                    "body": body,
                    "documents_referenced": sent_names,
                    "documents_attached": sent_names,
                })
                eid += 1

        # Manual reminder this season (some clients) — referencing what's still missing
        current_received_types = {r["document_type"] for r in current_receipts}
        current_missing = [d for d in curr_asked if d not in current_received_types]
        if current_missing and c["_responsiveness"] < 0.6:
            rem_date = min(TODAY, curr_req_date + timedelta(days=random.randint(10, 18)))
            if rem_date > curr_req_date and rem_date <= TODAY:
                emails.append({
                    "email_id": f"E{eid:05d}",
                    "thread_id": current_thread,
                    "client_id": c["client_id"],
                    "client_name": c["name"],
                    "tax_year_context": CURRENT_TAX_YEAR,
                    "direction": "outbound",
                    "from": prep["email"], "from_name": prep["name"],
                    "to": c["email"], "to_name": c["primary_contact_name"],
                    "date": rem_date.isoformat(),
                    "subject": f"Reminder: TY 2025 documents — {c['primary_form']}",
                    "body": (f"Hi {sal},\n\nCircling back — we still need:\n\n"
                             + "\n".join(f"  • {d}" for d in current_missing[:4]) +
                             f"\n\nAppreciate your help getting these over.\n\n{prep['name']}"),
                    "documents_referenced": current_missing[:4],
                    "documents_attached": [],
                })
                eid += 1

    emails.sort(key=lambda x: x["date"])
    return emails


# ============================================================================
# MEETING TRANSCRIPTS — topics match client entity type & filed tax forms
# ============================================================================
# Each scenario has an entity_filter — only assign to clients where it fits
MEETING_SCENARIOS = [
    {
        "title": "Q4 Tax Planning",
        "entity_filter": ("S-Corporation", "Partnership / LLC", "C-Corporation"),
        "exchange": [
            ("Partner", "Thanks for making time. Let's walk through Q4 and anything unusual this year."),
            ("Client", "Main thing is we restructured ownership in July. {partner_a} bought out {partner_b}'s 30% — agreement was amended in August."),
            ("Preparer", "That affects capital account reconciliation. We'll need the purchase agreement and all amendments."),
            ("Client", "Also opened a second location in {city}. State nexus there starting September."),
            ("Partner", "Good catch — we'll need state registrations and apportionment workpapers. Payroll in the new state?"),
            ("Client", "Two employees hired in October."),
            ("Preparer", "I'll set up multi-state payroll. Any fixed asset additions over $2,500?"),
            ("Client", "Equipment in November, about ${amt}K. I'll send the invoices and financing agreement."),
        ],
    },
    {
        "title": "Year-End Distributions & Basis Planning",
        "entity_filter": ("S-Corporation",),
        "exchange": [
            ("Partner", "Six weeks before year-end. What are you thinking on distributions?"),
            ("Client", "Want to take another $250K out before December 31."),
            ("Preparer", "Check basis first — last we tracked, you had about $180K of stock basis."),
            ("Client", "Oh. That's going to be a problem."),
            ("Partner", "Not necessarily. We can structure part as a loan repayment if loan basis is positive."),
            ("Client", "How about §179 for the new machines?"),
            ("Preparer", "Big win — $400K is well below the cap. We'll bake that into Q4 estimates."),
            ("Partner", "Have you logged engineering hours? R&D credit opportunity."),
            ("Client", "Not in a structured way. On the Q1 list."),
        ],
    },
    {
        "title": "Audit Kickoff",
        "entity_filter": ("C-Corporation", "Partnership / LLC"),
        "exchange": [
            ("Partner", "Welcome. We'll walk through timeline, PBC list, and changes since last year."),
            ("Client", "Major change: new revenue recognition policy as of Jan 1. Moved to over-time for 40% of contracts."),
            ("Preparer", "That's a 606 consideration. Did you restate comparatives?"),
            ("Client", "Yes, Q1 catch-up entry."),
            ("Partner", "We'll test the transition adjustments. Any new debt covenants?"),
            ("Client", "New $5M line of credit in June — 2.0x DSCR, 3.5x leverage."),
            ("Preparer", "I'll add covenant testing. Estimated wrap date?"),
            ("Client", "Audited financials by April 15 for our lender."),
        ],
    },
    {
        "title": "IRS CP2000 Notice Review",
        "entity_filter": ("Individual HNW", "Trust / Estate", "S-Corporation"),
        "exchange": [
            ("Client", "Got a CP2000 this morning — $47K in additional tax from a missing 1099-B."),
            ("Preparer", "Let me look... wash-sale reporting issue. Broker reported gross proceeds without basis."),
            ("Partner", "Classic. We'll respond with cost basis detail and request abatement."),
            ("Preparer", "I'll draft the response. Send me the 1099-B and trade confirmations."),
            ("Client", "How long does this take?"),
            ("Partner", "Response in 30 days, IRS typically closes within 90. Don't pay — we'll handle it."),
        ],
    },
    {
        "title": "Annual Tax Strategy Meeting",
        "entity_filter": ("Individual HNW",),
        "exchange": [
            ("Partner", "Big picture — any major life changes this year?"),
            ("Client", "Sold the rental property in Q2. Net gain around $380K."),
            ("Preparer", "We'll need the closing statement, original purchase docs, and any improvements you capitalized."),
            ("Client", "Also did a backdoor Roth conversion in November."),
            ("Partner", "Pro-rata rule applies — do you have any other pre-tax IRA balances?"),
            ("Client", "Traditional IRA from an old 401(k) rollover."),
            ("Preparer", "That complicates the conversion. We'll need year-end balances to calculate the taxable portion."),
            ("Partner", "Charitable giving for the year?"),
            ("Client", "Around $25K to the usual places. Donor-advised fund contributions."),
        ],
    },
    {
        "title": "Partnership Dissolution Planning",
        "entity_filter": ("Partnership / LLC",),
        "exchange": [
            ("Partner", "Understand you're thinking about restructuring the partnership."),
            ("Client", "Two partners want out. Rest of us want to continue."),
            ("Preparer", "Technical termination rules — if more than 50% of interests change hands, it triggers a new tax year."),
            ("Partner", "We should walk through Section 708 carefully. Timing matters."),
            ("Client", "They want to be bought out by year-end."),
            ("Preparer", "That could force a short-period return. Let's model both scenarios."),
            ("Partner", "Also — capital account implications for remaining partners. We'll need the updated operating agreement."),
        ],
    },
    {
        "title": "Non-Profit 990 Review",
        "entity_filter": ("Non-Profit",),
        "exchange": [
            ("Preparer", "Walking through the 990 before we file. Functional expense allocation looks high on fundraising."),
            ("Client", "We had the big gala this year. Direct event costs were significant."),
            ("Preparer", "We can separate special event costs from ongoing fundraising — that helps the program ratio."),
            ("Partner", "Any new related organizations to report on Schedule R?"),
            ("Client", "We started a 501(c)(4) advocacy arm in March."),
            ("Preparer", "That needs to be disclosed. I'll need the formation docs and any intercompany transactions."),
            ("Partner", "Executive compensation review — any changes to Board or officers?"),
            ("Client", "New CFO hired in June."),
        ],
    },
    {
        "title": "Schedule C Expat Return Prep",
        "entity_filter": ("Expat Individual",),
        "exchange": [
            ("Preparer", "Let's go through your 2024 days in country."),
            ("Client", "183 days in Singapore, 42 in the US, rest traveling."),
            ("Partner", "Good — you'll qualify for the Foreign Earned Income Exclusion under physical presence."),
            ("Preparer", "FBAR filing — total foreign account balances over $10K at any point?"),
            ("Client", "Yes. Probably around $280K peak across all accounts."),
            ("Partner", "We'll need the full account list with institution names and highest balance."),
            ("Preparer", "Any foreign pension contributions this year?"),
            ("Client", "Employer is contributing to a Singapore CPF. Around SGD 36K."),
        ],
    },
]


def generate_meeting_transcripts(clients, staff_by_id, n_meetings=30):
    transcripts = []
    for _ in range(n_meetings):
        # Pick a random scenario, then find a matching client
        scenario = random.choice(MEETING_SCENARIOS)
        eligible = [c for c in clients if c["entity_type"] in scenario["entity_filter"]]
        if not eligible:
            continue
        c = random.choice(eligible)
        prep = staff_by_id[c["preparer"]]
        part = staff_by_id[c["engagement_partner"]]
        mdate = fake.date_between(start_date=date(2025, 9, 1), end_date=date(2026, 3, 10))

        lines, minute = [], 0
        for role_label, template in scenario["exchange"]:
            speaker = {
                "Partner": part["name"],
                "Preparer": prep["name"],
                "Client": f"{c['primary_contact_name']} ({c['primary_contact_title']})",
            }[role_label]
            text = template.format(
                partner_a=fake.first_name(), partner_b=fake.first_name(),
                city=fake.city(), amt=random.choice([85, 120, 150, 180, 220]),
            )
            minute += random.randint(1, 4)
            lines.append(f"[{minute:02d}:{random.randint(10,59):02d}] {speaker}: {text}")

        transcripts.append({
            "meeting_id": f"M{c['client_id']}-{mdate.isoformat()}",
            "client_id": c["client_id"],
            "client_name": c["name"],
            "meeting_date": mdate.isoformat(),
            "meeting_title": scenario["title"],
            "duration_minutes": minute + random.randint(5, 15),
            "attendees": [
                {"name": part["name"], "role": part["role"], "internal": True},
                {"name": prep["name"], "role": prep["role"], "internal": True},
                {"name": c["primary_contact_name"], "role": c["primary_contact_title"], "internal": False},
            ],
            "transcript": "\n\n".join(lines),
            "recording_file": None,  # raw only — no AI-generated summary
        })
    return transcripts


# ============================================================================
# LEGISLATIVE UPDATES (external facts)
# ============================================================================
def generate_legislative_updates():
    return [
        {"update_id": "LEG001", "date": "2026-01-15",
         "source": "IRS Internal Revenue Bulletin 2026-3",
         "title": "Bonus Depreciation Phase-Down",
         "summary": "Section 168(k) bonus depreciation drops from 60% (2024) to 40% for qualified property placed in service after Dec 31, 2025.",
         "affects_forms": ["1120", "1120-S", "1065", "1040 + Sch C"],
         "affects_industries": ["Manufacturing", "Construction", "Real Estate", "Logistics & Transportation", "Agriculture"]},
        {"update_id": "LEG002", "date": "2026-02-03",
         "source": "IRS Notice 2026-12",
         "title": "Updated §174 R&D Capitalization Guidance",
         "summary": "New safe harbor allows deduction of up to $500K in domestic R&D expenditures if gross receipts under $31M.",
         "affects_forms": ["1120", "1120-S", "1065"],
         "affects_industries": ["Technology / SaaS", "Manufacturing", "Healthcare"]},
        {"update_id": "LEG003", "date": "2026-02-20",
         "source": "Treasury Department Announcement",
         "title": "Form 1099-DA Phased-In Reporting for Digital Assets",
         "summary": "Brokers must report digital-asset sales on new Form 1099-DA for transactions after Jan 1, 2026.",
         "affects_forms": ["1040", "1120", "1065", "1120-S"],
         "affects_industries": ["Financial Services", "Technology / SaaS"]},
        {"update_id": "LEG004", "date": "2026-01-28",
         "source": "California FTB Notice 2026-01",
         "title": "CA Pass-Through Entity Tax (PTET) Election Deadline",
         "summary": "CA PTET election for 2025 tax year due by June 15, 2026, with minimum $1,000 payment.",
         "affects_forms": ["1065", "1120-S"],
         "affects_industries": [], "affects_states": ["CA"]},
        {"update_id": "LEG005", "date": "2026-03-05",
         "source": "IRS Rev. Proc. 2026-14",
         "title": "Automatic Accounting Method Change for Inventory",
         "summary": "Expanded automatic consent for small-business inventory methods under §471(c).",
         "affects_forms": ["1120", "1120-S", "1065", "1040 + Sch C"],
         "affects_industries": ["Retail / E-commerce", "Manufacturing", "Restaurant / Hospitality", "Agriculture"]},
        {"update_id": "LEG006", "date": "2026-02-11",
         "source": "IRS IR-2026-18",
         "title": "Employee Retention Credit Enforcement Wave",
         "summary": "IRS expanding ERC audit activity. New questionnaire for claims above $50K.",
         "affects_forms": ["941-X", "1120", "1120-S", "1065"],
         "affects_industries": []},
        {"update_id": "LEG007", "date": "2026-03-01",
         "source": "DOL / IRS Joint Release",
         "title": "Form 5500 Electronic Filing Thresholds",
         "summary": "Audit-required participant count raised from 100 to 120.",
         "affects_forms": ["5500"], "affects_industries": []},
        {"update_id": "LEG008", "date": "2026-01-22",
         "source": "FinCEN Notice",
         "title": "Beneficial Ownership Information (BOI) Updates",
         "summary": "Updated deadlines for BOI reporting for entities formed in 2025.",
         "affects_forms": ["BOI Report"], "affects_industries": []},
    ]


# ============================================================================
# SAMPLE PDFs
# ============================================================================
def draw_invoice_pdf(path, client, vendor, items, invnum, inv_date):
    c = canvas.Canvas(str(path), pagesize=letter)
    w, h = letter
    c.setFont("Helvetica-Bold", 20)
    c.drawString(0.6 * inch, h - 0.8 * inch, vendor["name"])
    c.setFont("Helvetica", 9)
    c.drawString(0.6 * inch, h - 1.05 * inch, vendor["address"])
    c.drawString(0.6 * inch, h - 1.18 * inch, f"{vendor['city']}, {vendor['state']} {vendor['zip']}")
    c.drawString(0.6 * inch, h - 1.31 * inch, vendor["email"])
    c.setFont("Helvetica-Bold", 28)
    c.setFillColor(colors.HexColor("#4A6B8A"))
    c.drawRightString(w - 0.6 * inch, h - 0.8 * inch, "INVOICE")
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 9)
    c.drawRightString(w - 0.6 * inch, h - 1.05 * inch, f"Invoice #: {invnum}")
    c.drawRightString(w - 0.6 * inch, h - 1.18 * inch, f"Date: {inv_date}")
    c.setFont("Helvetica-Bold", 10)
    c.drawString(0.6 * inch, h - 2.0 * inch, "BILL TO")
    c.setFont("Helvetica", 10)
    c.drawString(0.6 * inch, h - 2.22 * inch, client["name"])
    c.drawString(0.6 * inch, h - 2.37 * inch, client["address"])
    c.drawString(0.6 * inch, h - 2.52 * inch, f"{client['city']}, {client['state']} {client['zip']}")
    y = h - 3.2 * inch
    c.setFillColor(colors.HexColor("#EAEAE3"))
    c.rect(0.6 * inch, y - 0.05 * inch, w - 1.2 * inch, 0.3 * inch, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(0.7 * inch, y + 0.05 * inch, "DESCRIPTION")
    c.drawRightString(5.0 * inch, y + 0.05 * inch, "QTY")
    c.drawRightString(6.2 * inch, y + 0.05 * inch, "RATE")
    c.drawRightString(w - 0.7 * inch, y + 0.05 * inch, "AMOUNT")
    y -= 0.4 * inch
    c.setFont("Helvetica", 9)
    subtotal = 0
    for desc, qty, rate in items:
        amt = qty * rate
        subtotal += amt
        c.drawString(0.7 * inch, y, desc)
        c.drawRightString(5.0 * inch, y, str(qty))
        c.drawRightString(6.2 * inch, y, f"${rate:,.2f}")
        c.drawRightString(w - 0.7 * inch, y, f"${amt:,.2f}")
        y -= 0.25 * inch
    tax = subtotal * 0.0875
    total = subtotal + tax
    y -= 0.2 * inch
    c.line(4.5 * inch, y + 0.15 * inch, w - 0.6 * inch, y + 0.15 * inch)
    c.setFont("Helvetica", 9)
    c.drawRightString(6.2 * inch, y, "Subtotal:")
    c.drawRightString(w - 0.7 * inch, y, f"${subtotal:,.2f}")
    y -= 0.22 * inch
    c.drawRightString(6.2 * inch, y, "Sales Tax (8.75%):")
    c.drawRightString(w - 0.7 * inch, y, f"${tax:,.2f}")
    y -= 0.25 * inch
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(6.2 * inch, y, "TOTAL:")
    c.drawRightString(w - 0.7 * inch, y, f"${total:,.2f}")
    c.save()
    return total


def generate_sample_invoices(clients, n=25):
    out = OUTPUT / "documents" / "invoices"
    out.mkdir(parents=True, exist_ok=True)
    vendors = [
        {"name": "Summit Office Supply Co.", "address": "412 Industrial Blvd",
         "city": "Portland", "state": "OR", "zip": "97201", "email": "billing@summitoffice.example"},
        {"name": "Northgate Legal Services PLLC", "address": "880 Main St Suite 400",
         "city": "Denver", "state": "CO", "zip": "80202", "email": "ar@northgatelegal.example"},
        {"name": "Bluestream IT Solutions", "address": "2201 Tech Park Dr",
         "city": "Austin", "state": "TX", "zip": "78759", "email": "invoices@bluestreamit.example"},
        {"name": "Marigold Marketing Agency", "address": "55 Commerce Way",
         "city": "Brooklyn", "state": "NY", "zip": "11201", "email": "accounts@marigoldmkt.example"},
        {"name": "Cedarwood Construction LLC", "address": "7712 Industrial Ave",
         "city": "Phoenix", "state": "AZ", "zip": "85034", "email": "billing@cedarwoodco.example"},
    ]
    items_map = {
        "IT": [("Managed services - Monthly", 1, 2500),
               ("Cloud backup (per TB)", 3, 185),
               ("Office 365 licenses (annual)", 25, 240)],
        "Legal": [("Corporate legal counsel (hrs)", 8, 485),
                  ("Contract review", 1, 1200),
                  ("Filing fees - Secretary of State", 1, 350)],
        "Office": [("Toner cartridges (case)", 2, 340),
                   ("Office supplies - Q1", 1, 825),
                   ("Printer service contract", 1, 600)],
        "Marketing": [("Monthly retainer - Brand strategy", 1, 6500),
                      ("Design hours", 14, 165),
                      ("Media buy - Q1", 1, 12000)],
        "Construction": [("HVAC install - Suite 200", 1, 28500),
                         ("Permits & inspections", 1, 2400),
                         ("Labor (hrs)", 80, 125)],
    }
    log = []
    ents = [c for c in clients if c["entity_type"] not in
            ("Individual HNW", "Trust / Estate", "Expat Individual")]
    for i in range(n):
        c = random.choice(ents)
        v = random.choice(vendors)
        cat = random.choice(list(items_map.keys()))
        items = items_map[cat]
        invnum = f"INV-2025-{random.randint(1000, 9999)}"
        inv_date = fake.date_between(start_date="-180d", end_date="-7d").isoformat()
        fn = f"invoice_{i+1:03d}_{c['client_id']}.pdf"
        total = draw_invoice_pdf(out / fn, c, v, items, invnum, inv_date)
        log.append({
            "invoice_id": invnum, "client_id": c["client_id"],
            "client_name": c["name"], "vendor": v["name"],
            "date": inv_date, "amount": round(total, 2),
            "expense_category": cat,
            "file": f"documents/invoices/{fn}",
        })
    return log


def draw_bank_stmt_pdf(path, client, month, txns, opening):
    c = canvas.Canvas(str(path), pagesize=letter)
    w, h = letter
    c.setFont("Helvetica-Bold", 16)
    c.drawString(0.6 * inch, h - 0.7 * inch, "Meridian Commerce Bank")
    c.setFont("Helvetica", 8)
    c.drawString(0.6 * inch, h - 0.9 * inch, "Member FDIC | 1-800-555-0199 | meridiancommerce.example")
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(w - 0.6 * inch, h - 0.7 * inch, "BUSINESS CHECKING STATEMENT")
    c.setFont("Helvetica", 9)
    c.drawRightString(w - 0.6 * inch, h - 0.9 * inch, f"Statement Period: {month}")
    c.setFont("Helvetica-Bold", 10)
    c.drawString(0.6 * inch, h - 1.5 * inch, "ACCOUNT HOLDER")
    c.setFont("Helvetica", 10)
    c.drawString(0.6 * inch, h - 1.7 * inch, client["name"])
    c.drawString(0.6 * inch, h - 1.85 * inch, client["address"])
    c.drawString(0.6 * inch, h - 2.0 * inch, f"{client['city']}, {client['state']} {client['zip']}")
    c.drawRightString(w - 0.6 * inch, h - 1.7 * inch, f"Account: ****{random.randint(1000, 9999)}")
    dep = sum(t[2] for t in txns if t[2] > 0)
    wd = sum(-t[2] for t in txns if t[2] < 0)
    closing = opening + dep - wd
    y = h - 2.5 * inch
    c.setFillColor(colors.HexColor("#EAEAE3"))
    c.rect(0.6 * inch, y - 0.8 * inch, w - 1.2 * inch, 0.8 * inch, fill=1, stroke=0)
    c.setFillColor(colors.black)
    for i, (label, val) in enumerate([("Opening Balance", opening), ("Total Deposits", dep),
                                       ("Total Withdrawals", -wd), ("Closing Balance", closing)]):
        x = 0.8 * inch + i * ((w - 1.6 * inch) / 4)
        c.setFont("Helvetica", 8)
        c.drawString(x, y - 0.25 * inch, label)
        c.setFont("Helvetica-Bold", 11)
        c.setFillColor(colors.HexColor("#6F8A63") if val >= 0 else colors.HexColor("#C87456"))
        c.drawString(x, y - 0.55 * inch, f"${val:,.2f}")
        c.setFillColor(colors.black)
    y = h - 3.7 * inch
    c.setFont("Helvetica-Bold", 9)
    c.drawString(0.6 * inch, y, "DATE")
    c.drawString(1.4 * inch, y, "DESCRIPTION")
    c.drawRightString(5.8 * inch, y, "AMOUNT")
    c.drawRightString(w - 0.6 * inch, y, "BALANCE")
    y -= 0.1 * inch
    c.line(0.6 * inch, y, w - 0.6 * inch, y)
    c.setFont("Helvetica", 8.5)
    y -= 0.2 * inch
    running = opening
    for d, desc, amt in txns[:22]:
        running += amt
        c.drawString(0.6 * inch, y, d)
        c.drawString(1.4 * inch, y, desc[:55])
        c.setFillColor(colors.HexColor("#6F8A63") if amt >= 0 else colors.HexColor("#C87456"))
        c.drawRightString(5.8 * inch, y, f"${amt:,.2f}")
        c.setFillColor(colors.black)
        c.drawRightString(w - 0.6 * inch, y, f"${running:,.2f}")
        y -= 0.2 * inch
        if y < 0.8 * inch:
            break
    c.save()


def generate_sample_bank_statements(clients, n=15):
    out = OUTPUT / "documents" / "bank_statements"
    out.mkdir(parents=True, exist_ok=True)
    vendors = ["Summit Office Supply", "Bluestream IT", "Marigold Marketing",
               "Northgate Legal", "Cedarwood Construction", "Stripe Payout",
               "Square Payout", "ADP Payroll", "Verizon Business", "AWS Monthly",
               "Delta Airlines", "Marriott Hotels", "Uber", "DoorDash",
               "Starbucks", "Client Deposit - ACH", "Wire - Customer Payment",
               "Rent - 100 Main St LLC"]
    log = []
    ents = [c for c in clients if c["entity_type"] not in ("Individual HNW", "Trust / Estate")]
    for i in range(n):
        c = random.choice(ents)
        month = random.choice(["October 2025", "November 2025", "December 2025", "January 2026"])
        opening = random.randint(15_000, 250_000)
        txns = []
        base = fake.date_between(start_date="-120d", end_date="-60d")
        for di in range(22):
            dt = (base + timedelta(days=di)).strftime("%m/%d/%Y")
            if random.random() < 0.4:
                amt = random.randint(2_000, 45_000)
                desc = random.choice(["Client Deposit - ACH", "Wire - Customer Payment",
                                       "Stripe Payout", "Square Payout"])
            else:
                amt = -random.randint(50, 8_000)
                desc = random.choice(vendors)
            txns.append((dt, desc, amt))
        fn = f"stmt_{i+1:03d}_{c['client_id']}_{month.replace(' ', '_')}.pdf"
        draw_bank_stmt_pdf(out / fn, c, month, txns, opening)
        log.append({
            "statement_id": f"BS{i+1:04d}", "client_id": c["client_id"],
            "client_name": c["name"], "month": month,
            "transaction_count": len(txns),
            "file": f"documents/bank_statements/{fn}",
        })
    return log


# ============================================================================
# REQUIRED DOCUMENTS — per-client overrides on top of the standard checklist
# ============================================================================
# Subset of clients who have non-standard additional filing requirements
_EXTRA_DOCS_BY_ENTITY = {
    "Individual HNW": [
        ["Schedule D Crypto Transactions"],
        ["K-1 Received", "AMT Worksheet"],
        ["Backdoor Roth Conversion Statement"],
        ["FBAR (FinCEN 114)", "Form 8938 FATCA"],
        ["Schedule E Rental Income/Loss"],
    ],
    "Expat Individual": [
        ["FBAR (FinCEN 114)", "Form 2555 Foreign Earned Income"],
        ["Form 8938 FATCA", "Foreign Pension Statement"],
        ["Host-Country Tax Return (translated)"],
    ],
    "S-Corporation": [
        ["R&D Credit Study (Form 6765)"],
        ["Section 199A DPAD Worksheet"],
        ["State PTET Election Confirmation"],
        ["ERC (Employee Retention Credit) Documentation"],
    ],
    "Partnership / LLC": [
        ["Section 743(b) Basis Adjustment Workpapers"],
        ["State PTET Election Confirmation"],
        ["Section 754 Election Statement"],
        ["Guaranteed Payment Reconciliation"],
    ],
    "C-Corporation": [
        ["ASC 740 Tax Provision Workpapers"],
        ["R&D Credit Study (Form 6765)", "Form 5471 Foreign Subsidiary"],
        ["Transfer Pricing Documentation"],
        ["Form 5472 Foreign-Owned US Corp"],
    ],
    "Sole Proprietor": [
        ["Home Office Calculation Worksheet"],
        ["Vehicle Log & Actual Expense Detail"],
        ["Form 8829 Home Office"],
    ],
    "Trust / Estate": [
        ["Grantor Trust Statement"],
        ["Form 706 Estate Tax Return (prior year)"],
        ["Charitable Remainder Trust Docs"],
    ],
    "Non-Profit": [
        ["Form 990-T Unrelated Business Income"],
        ["Schedule F Foreign Activities"],
        ["Political Activity Attestation"],
    ],
    "Single-Member LLC": [
        ["Home Office Calculation Worksheet"],
        ["Payroll Summary (if employees added)"],
    ],
}


def generate_required_documents(clients, tax_year=CURRENT_TAX_YEAR):
    """Per-client additional document overrides for the current tax year.
    About 40% of clients have non-standard requirements."""
    result = []
    for c in clients:
        extra_pool = _EXTRA_DOCS_BY_ENTITY.get(c["entity_type"], [])
        if not extra_pool or random.random() > 0.40:
            continue
        extras = random.choice(extra_pool)
        result.append({
            "client_id": c["client_id"],
            "tax_year": tax_year,
            "additional_documents": extras,
        })
    return result


# ============================================================================
# UNSTRUCTURED BANK FEED CSV (Gap 5)
# ============================================================================
_RAW_MEMO_TEMPLATES = [
    "AMZN Mktp US*{code}", "AMAZON WEB SERVICES AWS.AMAZON.CO", "GOOGLE *GSUITE_{code}",
    "UBER* TRIP HELP.UBER.COM CA", "LYFT *RIDE {code}", "DOORDASH*{code} DOORDASH.COM",
    "STARBUCKS STORE {n}", "WHOLEFDS {n} {code}", "COSTCO WHSE #{n}",
    "SHELL OIL {n} {code}", "BP#{n}{code}", "CHEVRON {n}",
    "DELTA AIR {code} ATLANTA GA", "UNITED {code} INFLIGHT", "SOUTHWEST {code}",
    "MARRIOTT {city} {code}", "HILTON HOTELS {code}", "AIRBNB * {code}",
    "USPS PO {n} {code}", "FED EX {code}", "UPS*{code}",
    "HOME DEPOT #{n}", "LOWES #{n} {code}", "GRAINGER {code}",
    "COMCAST BUSINESS {code}", "AT&T*{code}", "VERIZON*{code}",
    "STRIPE PAYOUT {code}", "SQUARE INC {code}", "PAYPAL TRANSFER {code}",
    "WIRE TRANSFER IN {code}", "ACH CREDIT {code} CCD", "ACH DEBIT {code}",
    "ZELLE PAYMENT TO {name}", "CHECK #{n}", "ATM WITHDRAWAL {n}",
    "INTUIT *QBOOKS {code}", "ADOBE SYSTEMS {code}", "MICROSOFT*{code}",
    "CLIENT PMT {code}", "REFUND {code}", "INTEREST PAYMENT",
    "LOAN PMT {n} {code}", "INSURANCE PMT {code}", "PAYROLL ADP {code}",
]

_CITIES_SHORT = ["NYC", "CHI", "LAX", "SEA", "DEN", "ATL", "BOS", "PHX", "DAL", "MIA"]


def _raw_memo() -> str:
    t = random.choice(_RAW_MEMO_TEMPLATES)
    return t.format(
        code="".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789", k=6)),
        n=random.randint(1000, 9999),
        city=random.choice(_CITIES_SHORT),
        name=fake.first_name().upper(),
    )


def _generate_unstructured_bank_feed(clients, n_rows=500):
    import csv
    out = OUTPUT / "unstructured_bank_feed.csv"
    ents = [c for c in clients if c["entity_type"] not in ("Individual HNW", "Trust / Estate")]
    rows = []
    base = date(2025, 1, 1)
    for _ in range(n_rows):
        c = random.choice(ents)
        txn_date = (base + timedelta(days=random.randint(0, 439))).isoformat()
        if random.random() < 0.35:
            amount = round(random.uniform(500, 45_000), 2)
        else:
            amount = -round(random.uniform(10, 12_000), 2)
        rows.append({
            "client_id": c["client_id"],
            "date": txn_date,
            "memo": _raw_memo(),
            "amount": amount,
            "balance": "",  # left blank — messy real-world feed
        })
    rows.sort(key=lambda x: (x["client_id"], x["date"]))
    with open(out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["client_id", "date", "memo", "amount", "balance"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"      {n_rows} raw transactions → {out}")


# ============================================================================
# FIRM CONFIG
# ============================================================================
def generate_firm_config():
    return {
        "firm_name": FIRM_NAME,
        "smtp_from_name": f"{FIRM_NAME} Tax Team",
        "smtp_from_email": f"tax@{FIRM_DOMAIN}",
        "default_tax_year": CURRENT_TAX_YEAR,
        "fiscal_year_end_month": 12,
        "timezone": "America/New_York",
        "portal_url": f"https://portal.{FIRM_DOMAIN}",
        "default_billing_rate": 250,
        "standard_extension_deadline": f"{CURRENT_TAX_YEAR + 1}-10-15",
    }


# ============================================================================
# MAIN
# ============================================================================
def save(name, data, directory=None):
    d = directory or OUTPUT
    (d / f"{name}.json").write_text(json.dumps(data, indent=2, default=str))


def main():
    OUTPUT.mkdir(exist_ok=True)
    tax_dir = OUTPUT / "tax_forms"
    tax_dir.mkdir(exist_ok=True)

    print("=" * 60)
    print("CPA FIRM DEMO DATA — PAST-ONLY RAW OBSERVATIONS")
    print("=" * 60)

    print("\n[1/9] Fetching real company names from SEC EDGAR...")
    edgar = fetch_edgar_companies()
    print(f"      {len(edgar)} names available")

    print("\n[2/9] Generating staff roster...")
    staff = generate_staff()
    staff_by_id = {s["staff_id"]: s for s in staff}
    print(f"      {len(staff)} staff")

    print("\n[3/9] Generating client book...")
    clients = generate_clients(edgar, staff, n=N_CLIENTS)
    counts = {}
    for c in clients:
        counts[c["entity_type"]] = counts.get(c["entity_type"], 0) + 1
    print(f"      {len(clients)} clients:")
    for t, n in sorted(counts.items(), key=lambda x: -x[1]):
        print(f"        {n:3d} × {t}")

    print("\n[4/9] Generating synthetic tax form JSONs...")
    w2_m = generate_w2_forms(clients, tax_dir / "w2")
    f1099_m = generate_1099_forms(clients, tax_dir)
    f1120s_m = generate_1120s_filings(clients, tax_dir / "1120s")
    f1065_m = generate_1065_filings(clients, tax_dir / "1065")
    tax_index = {
        "w2": w2_m,
        "1099_nec": [m for m in f1099_m if "1099_nec" in m["file"]],
        "1099_int": [m for m in f1099_m if "1099_int" in m["file"]],
        "1099_div": [m for m in f1099_m if "1099_div" in m["file"]],
        "1099_misc": [m for m in f1099_m if "1099_misc" in m["file"]],
        "1120s": f1120s_m,
        "1065": f1065_m,
    }
    print(f"      W-2:      {len(w2_m)} forms")
    print(f"      1099-NEC: {len(tax_index['1099_nec'])} bundles")
    print(f"      1099-INT: {len(tax_index['1099_int'])} bundles")
    print(f"      1099-DIV: {len(tax_index['1099_div'])} bundles")
    print(f"      1099-MISC:{len(tax_index['1099_misc'])} bundles")
    print(f"      1120-S:   {len(f1120s_m)} filings (with embedded K-1s)")
    print(f"      1065:     {len(f1065_m)} filings (with embedded K-1s)")

    print("\n[5/9] Generating document receipt history...")
    receipts = generate_document_receipt_history(clients, tax_index)
    linked = sum(1 for r in receipts if r["linked_tax_form_files"])
    by_year = {}
    for r in receipts:
        by_year[r["tax_year"]] = by_year.get(r["tax_year"], 0) + 1
    print(f"      {len(receipts)} documents received ({linked} linked to tax form JSONs)")
    for y, n in sorted(by_year.items()):
        tag = "(in progress)" if y == CURRENT_TAX_YEAR else ""
        print(f"        TY {y}: {n} {tag}")

    print("\n[6/9] Generating work log...")
    work_log = generate_work_log(clients, staff_by_id)
    chasing = [w for w in work_log if w["is_document_chasing"]]
    total_hrs = sum(w["hours"] for w in work_log)
    chasing_hrs = sum(w["hours"] for w in chasing)
    print(f"      {len(work_log)} entries, {total_hrs:,.0f} total hours")
    print(f"        {len(chasing)} entries ({chasing_hrs:,.0f} hrs) on document chasing")

    print("\n[7/9] Generating email threads (referencing documents)...")
    emails = generate_emails(clients, staff_by_id, receipts)
    threads = len(set(e["thread_id"] for e in emails))
    print(f"      {len(emails)} emails across {threads} threads")

    print("\n[8/9] Generating meeting transcripts...")
    meetings = generate_meeting_transcripts(clients, staff_by_id, n_meetings=30)
    print(f"      {len(meetings)} transcripts")

    print("\n[9/11] Generating legislative updates + sample PDFs...")
    leg = generate_legislative_updates()
    if HAS_REPORTLAB:
        invoices = generate_sample_invoices(clients, n=25)
        statements = generate_sample_bank_statements(clients, n=15)
    else:
        invoices, statements = [], []
    print(f"      {len(leg)} legislative updates, {len(invoices)} invoices, {len(statements)} statements")

    print("\n[10/11] Generating required_documents + firm_config...")
    required_docs = generate_required_documents(clients)
    firm_config = generate_firm_config()
    print(f"      {len(required_docs)} per-client required-document overrides")

    print("\n[11/11] Generating unstructured bank feed CSV...")
    _generate_unstructured_bank_feed(clients)

    # Strip internal fields before saving clients
    for c in clients:
        c.pop("_responsiveness", None)

    # Save
    print("\nSaving JSON files...")
    save("staff", staff)
    save("clients", clients)
    save("document_receipt_history", receipts)
    save("work_log", work_log)
    save("emails", emails)
    save("meeting_transcripts", meetings)
    save("legislative_updates", leg)
    save("invoice_index", invoices)
    save("bank_statement_index", statements)
    save("tax_forms_index", tax_index)
    save("required_documents", required_docs)
    save("firm_config", firm_config)

    # README
    total_tf = len(w2_m) + len(f1099_m) + len(f1120s_m) + len(f1065_m)
    (OUTPUT / "README.md").write_text(f"""# CPA Firm Demo Data — PAST-ONLY RAW OBSERVATIONS

Generated: {TODAY.strftime('%B %d, %Y')}
Firm: {FIRM_NAME}
Scenario: Mid-size firm, peak busy season (TY {CURRENT_TAX_YEAR} in progress,
TY {PRIOR_TAX_YEARS[-1]} and earlier on file). Staff drowning in document
chasing and manual reporting — your AI tool will optimize this.

## Design principle

Every record ALREADY HAPPENED. No expectations, no plans, no predictions.
Your agents consume this and produce the optimizations on top.

## Files

| File | Records | What it is |
|------|---------|---|
| clients.json | {len(clients)} | Static CRM records |
| staff.json | {len(staff)} | Firm roster |
| document_receipt_history.json | {len(receipts)} | Documents clients HAVE sent across years ({linked} linked to tax form JSONs) |
| work_log.json | {len(work_log)} | Hours actually burned — includes {chasing_hrs:,.0f} hrs on doc chasing |
| emails.json | {len(emails)} | Past correspondence — each references specific documents from receipt history |
| meeting_transcripts.json | {len(meetings)} | Past meetings — topics match client entity type & filed tax forms |
| legislative_updates.json | {len(leg)} | External facts (IRS, Treasury, state agencies) |
| invoice_index.json | {len(invoices)} | Sample vendor invoice PDFs |
| bank_statement_index.json | {len(statements)} | Sample bank statement PDFs |
| tax_forms_index.json | — | Master index of synthetic tax form JSONs |
| tax_forms/w2/*.json | {len(w2_m)} | Past W-2s (HNW, expat, S-Corp owners, C-Corp execs) |
| tax_forms/1099_nec/*.json | {len(tax_index['1099_nec'])} | 1099-NECs (bundled per client/year) |
| tax_forms/1099_int/*.json | {len(tax_index['1099_int'])} | 1099-INTs |
| tax_forms/1099_div/*.json | {len(tax_index['1099_div'])} | 1099-DIVs |
| tax_forms/1099_misc/*.json | {len(tax_index['1099_misc'])} | 1099-MISCs |
| tax_forms/1120s/*.json | {len(f1120s_m)} | Past S-Corp returns with embedded K-1s |
| tax_forms/1065/*.json | {len(f1065_m)} | Past partnership returns with embedded K-1s |

Total synthetic tax form files: {total_tf}

## NOT included (your agents generate these)

- Document expectations / missing-doc lists
- Task queue / assignments / plans
- Profitability / quadrant / margin scores
- Churn risk, responsiveness scores
- Unsent reminders

## Correlation

Every record references `client_id` (C0001–C{N_CLIENTS:04d}) and/or `staff_id`.

Key correlations:
- Each `document_receipt_history` entry for a past year has `linked_tax_form_files`
  pointing to the actual JSON(s) that were received
- Each email has `documents_referenced` and `documents_attached` — these
  match document_types that appear in the receipt history
- Each meeting's topic matches the client's entity_type (e.g., 1120-S
  basis discussion only for S-Corps; partnership dissolution only for Partnerships)
- Work log "is_document_chasing" entries are more frequent for clients with
  slower response patterns (visible in their email/receipt timing)

## For the W-2 OCR demo

Grab one synthetic W-2 image from `singhsays/fake-w2-us-tax-form-dataset`
on HuggingFace. The W-2 JSON files in `tax_forms/w2/` represent what the
structured extraction output should look like.
""")

    print("\n" + "=" * 60)
    print(f"DONE.  Output: {OUTPUT.absolute()}")
    print("=" * 60)


if __name__ == "__main__":
    main()
