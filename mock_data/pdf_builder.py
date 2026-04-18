"""
Minimal pure-Python PDF builder for synthetic tax documents.
No third-party dependencies - uses raw PDF 1.4 content streams.
"""
from __future__ import annotations
import textwrap
from io import BytesIO


class PDFDoc:
    """Builds a simple multi-page PDF with text content."""

    def __init__(self):
        self._pages: list[str] = []

    def add_page(self, lines: list[str]) -> None:
        """Add a page with the given text lines (plain text, no escaping of parens handled)."""
        self._pages.append(lines)

    def _escape(self, s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    def _ascii(self, s: str) -> str:
        """Replace non-ASCII chars that can't be encoded in PDF latin-1."""
        return s.replace("\u2014", "-").replace("\u2013", "-").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"').encode("latin-1", errors="replace").decode("latin-1")

    def _build_content(self, lines: list[str]) -> str:
        ops = ["BT", "/F1 9 Tf", "50 740 Td", "14 TL"]
        for line in lines:
            ops.append(f"({self._escape(self._ascii(line))}) Tj T*")
        ops.append("ET")
        return "\n".join(ops)

    def to_bytes(self) -> bytes:
        buf = BytesIO()
        offsets: list[int] = []

        def w(s: str) -> None:
            buf.write(s.encode("latin-1"))

        w("%PDF-1.4\n")

        # Object 1: Catalog
        offsets.append(buf.tell())
        w("1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")

        # Object 2: Pages (placeholder, filled later)
        pages_offset = buf.tell()
        offsets.append(pages_offset)
        page_count = len(self._pages)
        kids = " ".join(f"{i+3} 0 R" for i in range(page_count))
        w(f"2 0 obj\n<< /Type /Pages /Kids [{kids}] /Count {page_count} >>\nendobj\n")

        # Font object index
        font_obj = 3 + page_count
        content_start = 3 + page_count + 1

        # Page objects (3..3+page_count-1)
        content_objs: list[int] = []
        for i, lines in enumerate(self._pages):
            page_obj = 3 + i
            content_obj = content_start + i
            content_objs.append(content_obj)
            offsets.append(buf.tell())
            w(
                f"{page_obj} 0 obj\n"
                f"<< /Type /Page /Parent 2 0 R "
                f"/Resources << /Font << /F1 {font_obj} 0 R >> >> "
                f"/MediaBox [0 0 612 792] /Contents {content_obj} 0 R >>\n"
                f"endobj\n"
            )

        # Font object
        offsets.append(buf.tell())
        w(
            f"{font_obj} 0 obj\n"
            f"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>\n"
            f"endobj\n"
        )

        # Content stream objects
        for i, lines in enumerate(self._pages):
            content = self._build_content(lines)
            content_bytes = content.encode("latin-1")
            offsets.append(buf.tell())
            cobj = content_start + i
            w(f"{cobj} 0 obj\n<< /Length {len(content_bytes)} >>\nstream\n")
            buf.write(content_bytes)
            w("\nendstream\nendobj\n")

        # xref
        xref_pos = buf.tell()
        total_objs = 1 + 1 + page_count + 1 + page_count  # catalog+pages+pages+font+contents
        w(f"xref\n0 {total_objs + 1}\n")
        w("0000000000 65535 f \n")
        for off in offsets:
            w(f"{off:010d} 00000 n \n")

        w(f"trailer\n<< /Size {total_objs + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n")
        return buf.getvalue()


# ---------------------------------------------------------------------------
# Document generators
# ---------------------------------------------------------------------------

def _sep(width=60) -> str:
    return "-" * width


def w2(
    *,
    employer_name: str,
    employer_ein: str,
    employer_addr: str,
    employee_name: str,
    employee_ssn: str,  # synthetic: 000-XX-XXXX
    employee_addr: str,
    tax_year: int,
    box1_wages: float,
    box2_fed_withheld: float,
    box3_ss_wages: float,
    box4_ss_withheld: float,
    box5_medicare_wages: float,
    box6_medicare_withheld: float,
    box12_code: str = "",
    box12_amount: float = 0.0,
    state: str = "NY",
    state_wages: float | None = None,
    state_withheld: float | None = None,
) -> bytes:
    doc = PDFDoc()
    doc.add_page([
        f"FORM W-2  WAGE AND TAX STATEMENT  {tax_year}",
        _sep(),
        f"Copy B - To Be Filed With Employee's FEDERAL Tax Return",
        "",
        f"a  Employee's social security number:  {employee_ssn}",
        f"b  Employer identification number (EIN):  {employer_ein}",
        "",
        f"c  Employer's name, address, and ZIP code:",
        f"   {employer_name}",
        f"   {employer_addr}",
        "",
        f"e  Employee's first name and initial  Last name",
        f"   {employee_name}",
        f"f  Employee's address and ZIP code:",
        f"   {employee_addr}",
        "",
        _sep(),
        f"1  Wages, tips, other compensation   {box1_wages:>14,.2f}",
        f"2  Federal income tax withheld        {box2_fed_withheld:>14,.2f}",
        f"3  Social security wages              {box3_ss_wages:>14,.2f}",
        f"4  Social security tax withheld       {box4_ss_withheld:>14,.2f}",
        f"5  Medicare wages and tips            {box5_medicare_wages:>14,.2f}",
        f"6  Medicare tax withheld              {box6_medicare_withheld:>14,.2f}",
        *(
            [f"12a Code {box12_code}               {box12_amount:>14,.2f}"]
            if box12_code else []
        ),
        _sep(),
        f"15 State  {state}",
        f"16 State wages, tips, etc.           {(state_wages or box1_wages):>14,.2f}",
        f"17 State income tax                  {(state_withheld or box2_fed_withheld * 0.4):>14,.2f}",
        "",
        "This information is being furnished to the Internal Revenue Service.",
    ])
    return doc.to_bytes()


def f1099_nec(
    *,
    payer_name: str,
    payer_ein: str,
    payer_addr: str,
    recipient_name: str,
    recipient_ssn: str,
    recipient_addr: str,
    tax_year: int,
    box1_nec: float,
    box4_fed_withheld: float = 0.0,
    state: str = "NY",
    state_income: float | None = None,
    state_withheld: float = 0.0,
) -> bytes:
    doc = PDFDoc()
    doc.add_page([
        f"FORM 1099-NEC  NONEMPLOYEE COMPENSATION  {tax_year}",
        _sep(),
        "Copy B - For Recipient",
        "",
        f"PAYER's name, street address, city, state, ZIP:",
        f"  {payer_name}",
        f"  {payer_addr}",
        "",
        f"PAYER's TIN:  {payer_ein}",
        f"RECIPIENT's TIN:  {recipient_ssn}",
        "",
        f"RECIPIENT's name:",
        f"  {recipient_name}",
        f"  {recipient_addr}",
        "",
        _sep(),
        f"1  Nonemployee compensation           {box1_nec:>14,.2f}",
        f"4  Federal income tax withheld        {box4_fed_withheld:>14,.2f}",
        _sep(),
        f"6  State  {state}",
        f"7  State income                       {(state_income or box1_nec):>14,.2f}",
        f"8  State income tax withheld          {state_withheld:>14,.2f}",
        "",
        "This is important tax information and is being furnished to the IRS.",
    ])
    return doc.to_bytes()


def f1099_int(
    *,
    payer_name: str,
    payer_ein: str,
    payer_addr: str,
    recipient_name: str,
    recipient_ssn: str,
    recipient_addr: str,
    tax_year: int,
    box1_interest: float,
    box3_us_savings_bond: float = 0.0,
    box4_fed_withheld: float = 0.0,
    box8_tax_exempt: float = 0.0,
) -> bytes:
    doc = PDFDoc()
    doc.add_page([
        f"FORM 1099-INT  INTEREST INCOME  {tax_year}",
        _sep(),
        "Copy B - For Recipient",
        "",
        f"PAYER's name, street address, city, state, ZIP:",
        f"  {payer_name}",
        f"  {payer_addr}",
        "",
        f"PAYER's TIN:  {payer_ein}",
        f"RECIPIENT's TIN:  {recipient_ssn}",
        "",
        f"RECIPIENT's name:",
        f"  {recipient_name}",
        f"  {recipient_addr}",
        "",
        _sep(),
        f"1  Interest income                    {box1_interest:>14,.2f}",
        f"3  Interest on US Savings Bonds       {box3_us_savings_bond:>14,.2f}",
        f"4  Federal income tax withheld        {box4_fed_withheld:>14,.2f}",
        f"8  Tax-exempt interest                {box8_tax_exempt:>14,.2f}",
        "",
        "This is important tax information and is being furnished to the IRS.",
    ])
    return doc.to_bytes()


def f1099_div(
    *,
    payer_name: str,
    payer_ein: str,
    payer_addr: str,
    recipient_name: str,
    recipient_ssn: str,
    recipient_addr: str,
    tax_year: int,
    box1a_ordinary: float,
    box1b_qualified: float,
    box2a_cap_gain: float = 0.0,
    box4_fed_withheld: float = 0.0,
    box5_section199a: float = 0.0,
) -> bytes:
    doc = PDFDoc()
    doc.add_page([
        f"FORM 1099-DIV  DIVIDENDS AND DISTRIBUTIONS  {tax_year}",
        _sep(),
        "Copy B - For Recipient",
        "",
        f"PAYER's name, street address, city, state, ZIP:",
        f"  {payer_name}",
        f"  {payer_addr}",
        "",
        f"PAYER's TIN:  {payer_ein}",
        f"RECIPIENT's TIN:  {recipient_ssn}",
        "",
        f"RECIPIENT's name:",
        f"  {recipient_name}",
        f"  {recipient_addr}",
        "",
        _sep(),
        f"1a Total ordinary dividends           {box1a_ordinary:>14,.2f}",
        f"1b Qualified dividends                {box1b_qualified:>14,.2f}",
        f"2a Total capital gain distributions   {box2a_cap_gain:>14,.2f}",
        f"4  Federal income tax withheld        {box4_fed_withheld:>14,.2f}",
        f"5  Section 199A dividends             {box5_section199a:>14,.2f}",
        "",
        "This is important tax information and is being furnished to the IRS.",
    ])
    return doc.to_bytes()


def f1099_b(
    *,
    broker_name: str,
    broker_ein: str,
    broker_addr: str,
    recipient_name: str,
    recipient_ssn: str,
    recipient_addr: str,
    tax_year: int,
    transactions: list[dict],  # {desc, acquired, sold, proceeds, cost_basis, gain_loss}
) -> bytes:
    doc = PDFDoc()
    lines = [
        f"FORM 1099-B  PROCEEDS FROM BROKER AND BARTER EXCHANGE TRANSACTIONS  {tax_year}",
        _sep(),
        "Copy B - For Recipient",
        "",
        f"PAYER (Broker): {broker_name}",
        f"  {broker_addr}",
        f"  TIN: {broker_ein}",
        "",
        f"RECIPIENT: {recipient_name}",
        f"  {recipient_addr}",
        f"  TIN: {recipient_ssn}",
        "",
        _sep(),
        f"{'Description':<25} {'Acquired':<12} {'Sold':<12} {'Proceeds':>12} {'Cost Basis':>12} {'Gain/Loss':>12}",
        _sep(85),
    ]
    total_proceeds = 0.0
    total_basis = 0.0
    total_gl = 0.0
    for t in transactions:
        lines.append(
            f"{t['desc']:<25} {t['acquired']:<12} {t['sold']:<12} "
            f"{t['proceeds']:>12,.2f} {t['cost_basis']:>12,.2f} {t['gain_loss']:>12,.2f}"
        )
        total_proceeds += t["proceeds"]
        total_basis += t["cost_basis"]
        total_gl += t["gain_loss"]
    lines += [
        _sep(85),
        f"{'TOTALS':<51} {total_proceeds:>12,.2f} {total_basis:>12,.2f} {total_gl:>12,.2f}",
        "",
        "Short-term transactions reported on Form 8949, Box A.",
        "Basis reported to the IRS.",
        "This is important tax information and is being furnished to the IRS.",
    ]
    doc.add_page(lines)
    return doc.to_bytes()


def f1099_r(
    *,
    payer_name: str,
    payer_ein: str,
    payer_addr: str,
    recipient_name: str,
    recipient_ssn: str,
    recipient_addr: str,
    tax_year: int,
    box1_gross: float,
    box2a_taxable: float,
    box4_fed_withheld: float,
    box7_dist_code: str,
    box7_ira_sep_simple: bool = True,
) -> bytes:
    doc = PDFDoc()
    doc.add_page([
        f"FORM 1099-R  DISTRIBUTIONS FROM PENSIONS, ANNUITIES, ETC.  {tax_year}",
        _sep(),
        "Copy B - Report this income on your federal tax return.",
        "",
        f"PAYER's name, street address, city, state, ZIP:",
        f"  {payer_name}",
        f"  {payer_addr}",
        "",
        f"PAYER's TIN:  {payer_ein}",
        f"RECIPIENT's TIN:  {recipient_ssn}",
        "",
        f"RECIPIENT's name:",
        f"  {recipient_name}",
        f"  {recipient_addr}",
        "",
        _sep(),
        f"1  Gross distribution                 {box1_gross:>14,.2f}",
        f"2a Taxable amount                     {box2a_taxable:>14,.2f}",
        f"4  Federal income tax withheld        {box4_fed_withheld:>14,.2f}",
        f"7  Distribution code(s): {box7_dist_code}",
        f"   IRA/SEP/SIMPLE: {'Yes' if box7_ira_sep_simple else 'No'}",
        "",
        "This is important tax information and is being furnished to the IRS.",
    ])
    return doc.to_bytes()


def ssa_1099(
    *,
    recipient_name: str,
    recipient_ssn: str,
    tax_year: int,
    box3_benefits: float,
    box4_repayment: float = 0.0,
    box6_vol_withheld: float = 0.0,
) -> bytes:
    doc = PDFDoc()
    doc.add_page([
        f"SOCIAL SECURITY BENEFIT STATEMENT",
        f"Form SSA-1099  {tax_year}",
        _sep(),
        "IMPORTANT: This form should be kept with your tax records.",
        "",
        f"Beneficiary's Social Security Number:  {recipient_ssn}",
        f"Beneficiary's Name:  {recipient_name}",
        "",
        _sep(),
        f"Box 3  Total Benefits Paid in {tax_year}     {box3_benefits:>14,.2f}",
        f"Box 4  Benefits Repaid to SSA              {box4_repayment:>14,.2f}",
        f"       Net Benefits (Box 5)                {box3_benefits - box4_repayment:>14,.2f}",
        f"Box 6  Voluntary Federal Income Tax        {box6_vol_withheld:>14,.2f}",
        "       Withheld",
        "",
        "This information is being provided to the Internal Revenue Service.",
        "If you believe the information is incorrect, contact SSA at 1-800-772-1213.",
    ])
    return doc.to_bytes()


def f1098(
    *,
    lender_name: str,
    lender_ein: str,
    lender_addr: str,
    borrower_name: str,
    borrower_ssn: str,
    borrower_addr: str,
    tax_year: int,
    box1_mortgage_interest: float,
    box2_outstanding_principal: float,
    box5_mortgage_insurance: float = 0.0,
    property_addr: str = "",
) -> bytes:
    doc = PDFDoc()
    doc.add_page([
        f"FORM 1098  MORTGAGE INTEREST STATEMENT  {tax_year}",
        _sep(),
        "Copy B - For Payer/Borrower",
        "",
        f"RECIPIENT/LENDER's name, address, ZIP:",
        f"  {lender_name}",
        f"  {lender_addr}",
        f"  TIN: {lender_ein}",
        "",
        f"PAYER/BORROWER's name, address:",
        f"  {borrower_name}",
        f"  {borrower_addr}",
        f"  SSN: {borrower_ssn}",
        "",
        *(
            [f"Property (or other) securing mortgage:",
             f"  {property_addr}", ""]
            if property_addr else []
        ),
        _sep(),
        f"1  Mortgage interest received         {box1_mortgage_interest:>14,.2f}",
        f"   from payer(s)/borrower(s)",
        f"2  Outstanding mortgage principal     {box2_outstanding_principal:>14,.2f}",
        f"5  Mortgage insurance premiums        {box5_mortgage_insurance:>14,.2f}",
        "",
        "This information is being furnished to the IRS.",
    ])
    return doc.to_bytes()


def f1099_k(
    *,
    filer_name: str,
    filer_ein: str,
    filer_addr: str,
    payee_name: str,
    payee_ein: str,
    payee_addr: str,
    tax_year: int,
    box1a_gross: float,
    monthly_amounts: list[float],  # 12 values Jan-Dec
) -> bytes:
    doc = PDFDoc()
    months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
    doc.add_page([
        f"FORM 1099-K  PAYMENT CARD AND THIRD PARTY NETWORK TRANSACTIONS  {tax_year}",
        _sep(),
        "Copy B - For Payee",
        "",
        f"Filer's name, address, ZIP:",
        f"  {filer_name}",
        f"  {filer_addr}",
        f"  TIN: {filer_ein}",
        "",
        f"Payee's name, address:",
        f"  {payee_name}",
        f"  {payee_addr}",
        f"  EIN/SSN: {payee_ein}",
        "",
        _sep(),
        f"1a Gross amount of payment card/      {box1a_gross:>14,.2f}",
        f"   third party network transactions",
        "",
        "Monthly breakdown:",
        *[f"   {months[i]}  {monthly_amounts[i]:>10,.2f}" for i in range(12)],
        "",
        "This is important tax information being furnished to the IRS.",
    ])
    return doc.to_bytes()


def bank_statement(
    *,
    bank_name: str,
    account_holder: str,
    account_number_last4: str,
    period_start: str,
    period_end: str,
    opening_balance: float,
    transactions: list[dict],  # {date, description, debit, credit}
    interest_earned: float = 0.0,
) -> bytes:
    closing = opening_balance + sum(
        t.get("credit", 0) - t.get("debit", 0) for t in transactions
    ) + interest_earned

    doc = PDFDoc()
    lines = [
        f"{bank_name}",
        f"Account Statement",
        _sep(),
        f"Account Holder:  {account_holder}",
        f"Account Number:  XXXX-XXXX-{account_number_last4}",
        f"Statement Period:  {period_start} through {period_end}",
        "",
        f"Opening Balance:                      {opening_balance:>14,.2f}",
        "",
        _sep(),
        f"{'Date':<12} {'Description':<30} {'Debit':>12} {'Credit':>12}",
        _sep(68),
    ]
    for t in transactions:
        debit = t.get("debit", 0)
        credit = t.get("credit", 0)
        lines.append(
            f"{t['date']:<12} {t['description']:<30} "
            f"{debit:>12,.2f} {credit:>12,.2f}"
            if debit or credit else
            f"{t['date']:<12} {t['description']:<30}"
        )
    lines += [
        _sep(68),
        f"Interest Earned:                      {interest_earned:>14,.2f}",
        f"Closing Balance:                      {closing:>14,.2f}",
        "",
        "Member FDIC. Equal Housing Lender.",
    ]
    doc.add_page(lines)
    return doc.to_bytes()


def brokerage_statement(
    *,
    broker_name: str,
    account_holder: str,
    account_number_last4: str,
    tax_year: int,
    period: str,
    holdings: list[dict],  # {ticker, shares, price, market_value, cost_basis, unrealized_gl}
    dividends_received: float = 0.0,
    interest_received: float = 0.0,
    cash_balance: float = 0.0,
) -> bytes:
    doc = PDFDoc()
    lines = [
        f"{broker_name}",
        f"Account Statement - {period}",
        _sep(),
        f"Account Holder:  {account_holder}",
        f"Account Number:  ****{account_number_last4}",
        f"Tax Year:  {tax_year}",
        "",
        _sep(),
        f"HOLDINGS SUMMARY",
        f"{'Ticker':<8} {'Shares':>10} {'Price':>10} {'Mkt Value':>14} {'Cost Basis':>14} {'Unreal G/L':>14}",
        _sep(70),
    ]
    total_value = 0.0
    total_basis = 0.0
    total_gl = 0.0
    for h in holdings:
        lines.append(
            f"{h['ticker']:<8} {h['shares']:>10,.3f} {h['price']:>10,.2f} "
            f"{h['market_value']:>14,.2f} {h['cost_basis']:>14,.2f} {h['unrealized_gl']:>14,.2f}"
        )
        total_value += h["market_value"]
        total_basis += h["cost_basis"]
        total_gl += h["unrealized_gl"]
    lines += [
        _sep(70),
        f"{'TOTAL':<30} {total_value:>14,.2f} {total_basis:>14,.2f} {total_gl:>14,.2f}",
        "",
        f"Cash Balance:                         {cash_balance:>14,.2f}",
        f"Total Account Value:                  {total_value + cash_balance:>14,.2f}",
        "",
        f"Dividends Received YTD:               {dividends_received:>14,.2f}",
        f"Interest Received YTD:                {interest_received:>14,.2f}",
    ]
    doc.add_page(lines)
    return doc.to_bytes()


def property_management_statement(
    *,
    pm_company: str,
    property_addr: str,
    owner_name: str,
    period: str,
    gross_rent: float,
    vacancy_loss: float = 0.0,
    management_fee: float = 0.0,
    repairs: list[dict] | None = None,  # {date, description, amount}
    property_tax: float = 0.0,
    insurance: float = 0.0,
    utilities: float = 0.0,
) -> bytes:
    repairs = repairs or []
    total_expenses = management_fee + sum(r["amount"] for r in repairs) + property_tax + insurance + utilities
    net_income = gross_rent - vacancy_loss - total_expenses

    doc = PDFDoc()
    lines = [
        f"{pm_company}",
        f"Property Management Statement - {period}",
        _sep(),
        f"Property:  {property_addr}",
        f"Owner:     {owner_name}",
        "",
        _sep(),
        f"INCOME",
        f"  Gross Rent Collected:               {gross_rent:>14,.2f}",
        f"  Less: Vacancy / Credit Loss:       {vacancy_loss:>14,.2f}",
        f"  Effective Gross Income:             {gross_rent - vacancy_loss:>14,.2f}",
        "",
        f"EXPENSES",
        f"  Management Fee ({management_fee/gross_rent*100:.1f}%):         {management_fee:>14,.2f}" if gross_rent else f"  Management Fee:                     {management_fee:>14,.2f}",
        *[f"  Repair - {r['date']} {r['description'][:20]:<20} {r['amount']:>10,.2f}" for r in repairs],
        f"  Property Tax:                       {property_tax:>14,.2f}",
        f"  Insurance:                          {insurance:>14,.2f}",
        f"  Utilities:                          {utilities:>14,.2f}",
        f"  Total Expenses:                     {total_expenses:>14,.2f}",
        "",
        _sep(),
        f"  NET OPERATING INCOME:               {net_income:>14,.2f}",
        "",
        "Owner disbursement processed within 5 business days of statement date.",
    ]
    doc.add_page(lines)
    return doc.to_bytes()


def rent_roll(
    *,
    property_addr: str,
    owner_name: str,
    as_of_date: str,
    units: list[dict],  # {unit, tenant, lease_start, lease_end, monthly_rent, status, balance}
) -> bytes:
    doc = PDFDoc()
    lines = [
        f"RENT ROLL",
        f"As of {as_of_date}",
        _sep(),
        f"Property:  {property_addr}",
        f"Owner:     {owner_name}",
        "",
        f"{'Unit':<8} {'Tenant':<22} {'Lease Start':<12} {'Lease End':<12} {'Mo. Rent':>10} {'Status':<12} {'Balance':>10}",
        _sep(88),
    ]
    total_rent = 0.0
    for u in units:
        lines.append(
            f"{u['unit']:<8} {u['tenant']:<22} {u['lease_start']:<12} {u['lease_end']:<12} "
            f"{u['monthly_rent']:>10,.2f} {u['status']:<12} {u['balance']:>10,.2f}"
        )
        if u["status"] == "occupied":
            total_rent += u["monthly_rent"]
    lines += [
        _sep(88),
        f"{'Total Monthly Rent (occupied):':<50} {total_rent:>10,.2f}",
        f"Occupancy Rate: {len([u for u in units if u['status'] == 'occupied'])}/{len(units)} units",
    ]
    doc.add_page(lines)
    return doc.to_bytes()
