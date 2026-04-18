"""
Schemas per supported form kind. Each schema defines:
- the field keys we expect
- which fields are money (stored as integer minor units)
- the prompt the LLM receives (PII-free — tokens only after redaction)

New form types require a schema here plus a range-check in
`agents.anomaly.checks`.

Supported form kinds match the FORM_KIND_CHOICES in documents/models.py:
  w2, 1099_nec, 1099_int, 1099_div, 1099_b, 1099_r, 1098, k1, statement
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    is_money: bool = False
    required: bool = True


@dataclass(frozen=True)
class FormSchema:
    form_kind: str
    fields: tuple[FieldSpec, ...]
    prompt_instructions: str

    def field_keys(self) -> tuple[str, ...]:
        return tuple(f.key for f in self.fields)

    def money_keys(self) -> frozenset[str]:
        return frozenset(f.key for f in self.fields if f.is_money)


# ---------------------------------------------------------------------------
# W-2
# ---------------------------------------------------------------------------

W2 = FormSchema(
    form_kind="w2",
    fields=(
        FieldSpec("employer_ein", "Employer EIN (Box b)"),
        FieldSpec("employer_name", "Employer name (Box c)"),
        FieldSpec("employee_tin", "Employee SSN (Box a)"),
        FieldSpec("box_1_wages", "Box 1 — Wages, tips, other compensation", is_money=True),
        FieldSpec("box_2_fed_withheld", "Box 2 — Federal income tax withheld", is_money=True),
        FieldSpec("box_3_ss_wages", "Box 3 — Social Security wages", is_money=True),
        FieldSpec("box_4_ss_withheld", "Box 4 — Social Security tax withheld", is_money=True),
        FieldSpec("box_5_medicare_wages", "Box 5 — Medicare wages and tips", is_money=True),
        FieldSpec("box_6_medicare_withheld", "Box 6 — Medicare tax withheld", is_money=True),
        FieldSpec("tax_year", "Tax year"),
    ),
    prompt_instructions=(
        "This is a US Form W-2 Wage and Tax Statement. Extract the listed fields. "
        "Return money amounts as dollar decimals (e.g. \"52340.12\"), without currency "
        "symbols. If a field is not legibly present, return null and confidence 0.0. "
        "Never invent values."
    ),
)


# ---------------------------------------------------------------------------
# 1099-NEC (Non-Employee Compensation)
# ---------------------------------------------------------------------------

F1099_NEC = FormSchema(
    form_kind="1099_nec",
    fields=(
        FieldSpec("payer_ein", "Payer EIN"),
        FieldSpec("payer_name", "Payer name"),
        FieldSpec("recipient_tin", "Recipient TIN / SSN"),
        FieldSpec("box_1_nec", "Box 1 — Nonemployee compensation", is_money=True),
        FieldSpec("box_4_fed_withheld", "Box 4 — Federal income tax withheld", is_money=True, required=False),
        FieldSpec("tax_year", "Tax year"),
    ),
    prompt_instructions=(
        "This is a US Form 1099-NEC (Nonemployee Compensation). Extract the listed fields. "
        "Return money amounts as dollar decimals without currency symbols. "
        "Payer EIN format: XX-XXXXXXX. Return null + confidence 0.0 for absent fields."
    ),
)


# ---------------------------------------------------------------------------
# 1099-INT (Interest Income)
# ---------------------------------------------------------------------------

F1099_INT = FormSchema(
    form_kind="1099_int",
    fields=(
        FieldSpec("payer_ein", "Payer EIN"),
        FieldSpec("payer_name", "Payer name"),
        FieldSpec("recipient_tin", "Recipient TIN / SSN"),
        FieldSpec("box_1_interest", "Box 1 — Interest income", is_money=True),
        FieldSpec("box_3_us_savings_bond", "Box 3 — Interest on US Savings Bonds/T-Bills", is_money=True, required=False),
        FieldSpec("box_4_fed_withheld", "Box 4 — Federal income tax withheld", is_money=True, required=False),
        FieldSpec("tax_year", "Tax year"),
    ),
    prompt_instructions=(
        "This is a US Form 1099-INT (Interest Income). Extract the listed fields. "
        "Return money amounts as dollar decimals without currency symbols. "
        "Return null + confidence 0.0 for absent or zero fields."
    ),
)


# ---------------------------------------------------------------------------
# 1099-DIV (Dividends and Distributions)
# ---------------------------------------------------------------------------

F1099_DIV = FormSchema(
    form_kind="1099_div",
    fields=(
        FieldSpec("payer_ein", "Payer EIN"),
        FieldSpec("payer_name", "Payer name"),
        FieldSpec("recipient_tin", "Recipient TIN / SSN"),
        FieldSpec("box_1a_ordinary_dividends", "Box 1a — Total ordinary dividends", is_money=True),
        FieldSpec("box_1b_qualified_dividends", "Box 1b — Qualified dividends", is_money=True, required=False),
        FieldSpec("box_2a_total_cap_gain", "Box 2a — Total capital gain distributions", is_money=True, required=False),
        FieldSpec("box_4_fed_withheld", "Box 4 — Federal income tax withheld", is_money=True, required=False),
        FieldSpec("tax_year", "Tax year"),
    ),
    prompt_instructions=(
        "This is a US Form 1099-DIV (Dividends and Distributions). Extract the listed fields. "
        "Return money amounts as dollar decimals without currency symbols. "
        "Return null + confidence 0.0 for absent fields."
    ),
)


# ---------------------------------------------------------------------------
# 1099-R (Distributions from Pensions, Annuities, Retirement Plans)
# ---------------------------------------------------------------------------

F1099_R = FormSchema(
    form_kind="1099_r",
    fields=(
        FieldSpec("payer_ein", "Payer EIN"),
        FieldSpec("payer_name", "Payer name"),
        FieldSpec("recipient_tin", "Recipient TIN / SSN"),
        FieldSpec("box_1_gross_distribution", "Box 1 — Gross distribution", is_money=True),
        FieldSpec("box_2a_taxable_amount", "Box 2a — Taxable amount", is_money=True, required=False),
        FieldSpec("box_4_fed_withheld", "Box 4 — Federal income tax withheld", is_money=True, required=False),
        FieldSpec("box_7_distribution_code", "Box 7 — Distribution code"),
        FieldSpec("tax_year", "Tax year"),
    ),
    prompt_instructions=(
        "This is a US Form 1099-R (Distributions from Pensions, Annuities, Retirement). "
        "Extract the listed fields. Return money amounts as dollar decimals without currency symbols. "
        "Box 7 distribution code is typically a number or letter (e.g. 1, 2, 7, G, D). "
        "Return null + confidence 0.0 for absent fields."
    ),
)


# ---------------------------------------------------------------------------
# 1098 (Mortgage Interest Statement)
# ---------------------------------------------------------------------------

F1098 = FormSchema(
    form_kind="1098",
    fields=(
        FieldSpec("lender_ein", "Lender EIN"),
        FieldSpec("lender_name", "Lender name"),
        FieldSpec("borrower_tin", "Borrower SSN / TIN"),
        FieldSpec("box_1_mortgage_interest", "Box 1 — Mortgage interest received from payer(s)/borrower(s)", is_money=True),
        FieldSpec("box_2_outstanding_principal", "Box 2 — Outstanding mortgage principal", is_money=True, required=False),
        FieldSpec("box_5_mortgage_insurance", "Box 5 — Mortgage insurance premiums", is_money=True, required=False),
        FieldSpec("property_address", "Address of property securing mortgage", required=False),
        FieldSpec("tax_year", "Tax year"),
    ),
    prompt_instructions=(
        "This is a US Form 1098 Mortgage Interest Statement. Extract the listed fields. "
        "Return money amounts as dollar decimals without currency symbols. "
        "Return null + confidence 0.0 for absent fields."
    ),
)


# ---------------------------------------------------------------------------
# K-1 (Partner's/Shareholder's Share of Income)
# ---------------------------------------------------------------------------

K1 = FormSchema(
    form_kind="k1",
    fields=(
        FieldSpec("entity_ein", "Entity EIN (partnership or S-corp)"),
        FieldSpec("entity_name", "Entity name"),
        FieldSpec("partner_tin", "Partner / shareholder TIN"),
        FieldSpec("box_1_ordinary_income", "Box 1 — Ordinary business income (loss)", is_money=True),
        FieldSpec("box_2_net_rental_income", "Box 2 — Net rental real estate income (loss)", is_money=True, required=False),
        FieldSpec("box_5_interest_income", "Box 5 — Interest income", is_money=True, required=False),
        FieldSpec("box_6a_ordinary_dividends", "Box 6a — Ordinary dividends", is_money=True, required=False),
        FieldSpec("box_7_royalties", "Box 7 — Royalties", is_money=True, required=False),
        FieldSpec("tax_year", "Tax year"),
        FieldSpec("schedule_type", "Schedule type: K-1 (1065) partnership or K-1 (1120-S) S-corp"),
    ),
    prompt_instructions=(
        "This is a Schedule K-1 from either Form 1065 (Partnership) or Form 1120-S (S-Corporation). "
        "Extract the listed fields. Return money amounts as dollar decimals, losses as negative values. "
        "Set schedule_type to '1065' or '1120-S' based on the form header. "
        "Return null + confidence 0.0 for absent fields."
    ),
)


# ---------------------------------------------------------------------------
# Generic statement (bank / brokerage — limited structured extraction)
# ---------------------------------------------------------------------------

STATEMENT = FormSchema(
    form_kind="statement",
    fields=(
        FieldSpec("institution_name", "Financial institution name"),
        FieldSpec("account_holder", "Account holder name"),
        FieldSpec("account_type", "Account type (checking, savings, brokerage, etc.)"),
        FieldSpec("statement_period_start", "Statement period start date"),
        FieldSpec("statement_period_end", "Statement period end date"),
        FieldSpec("opening_balance", "Opening / beginning balance", is_money=True, required=False),
        FieldSpec("closing_balance", "Closing / ending balance", is_money=True, required=False),
        FieldSpec("total_deposits", "Total deposits / credits", is_money=True, required=False),
        FieldSpec("total_withdrawals", "Total withdrawals / debits", is_money=True, required=False),
        FieldSpec("interest_earned", "Interest earned / dividends credited", is_money=True, required=False),
    ),
    prompt_instructions=(
        "This is a financial account statement (bank, brokerage, or similar). "
        "Extract the summary fields listed — do not attempt to enumerate individual transactions. "
        "Return money amounts as dollar decimals without currency symbols. "
        "Return null + confidence 0.0 for absent fields."
    ),
)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

SCHEMAS: Mapping[str, FormSchema] = {
    "w2": W2,
    "1099_nec": F1099_NEC,
    "1099_int": F1099_INT,
    "1099_div": F1099_DIV,
    "1099_r": F1099_R,
    "1098": F1098,
    "k1": K1,
    "statement": STATEMENT,
}


def schema_for(form_kind: str) -> FormSchema | None:
    return SCHEMAS.get(form_kind)
