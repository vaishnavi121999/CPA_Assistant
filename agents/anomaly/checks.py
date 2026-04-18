"""
Flag checks. Each returns a list of `CandidateFlag` which the Celery
task materializes into DB `Flag` rows.

`CandidateFlag` is a plain dataclass — no Django import here so this
module is testable without a DB. Messages must be PII-safe (never
include SSN digits, employer names, raw amounts in non-rounded form).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class CandidateFlag:
    reason: str
    severity: str  # "info" | "warn" | "block"
    message: str
    field_key: str | None = None


# Default per-firm threshold; overrideable once firm settings exist.
DEFAULT_CONFIDENCE_THRESHOLD = 0.85


def check_confidence(
    fields: Iterable, *, threshold: float = DEFAULT_CONFIDENCE_THRESHOLD
) -> list[CandidateFlag]:
    """`fields` is any iterable of objects with .key and .confidence."""
    out: list[CandidateFlag] = []
    for f in fields:
        if f.confidence < threshold:
            out.append(
                CandidateFlag(
                    reason="low_confidence",
                    severity="warn",
                    message=f"extraction confidence {f.confidence:.2f} below threshold {threshold:.2f}",
                    field_key=f.key,
                )
            )
    return out


# Range sanity per W-2 box. Upper bounds are "this would be a suspicious
# salary for a single W-2" not "IRS ceiling" — we want to flag not reject.
W2_RANGES: dict[str, tuple[int, int]] = {
    # Units: integer cents.
    "box_1_wages": (0, 10_000_000_00),
    "box_2_fed_withheld": (0, 5_000_000_00),
    "box_3_ss_wages": (0, 10_000_000_00),
    "box_4_ss_withheld": (0, 1_000_000_00),
    "box_5_medicare_wages": (0, 10_000_000_00),
    "box_6_medicare_withheld": (0, 1_000_000_00),
}


def check_ranges(form_kind: str, fields: Iterable) -> list[CandidateFlag]:
    if form_kind != "w2":
        return []
    out: list[CandidateFlag] = []
    for f in fields:
        bounds = W2_RANGES.get(f.key)
        if bounds is None or f.value_minor_units is None:
            continue
        lo, hi = bounds
        if f.value_minor_units < lo or f.value_minor_units > hi:
            out.append(
                CandidateFlag(
                    reason="range_anomaly",
                    severity="warn",
                    message=f"{f.key} outside expected range",
                    field_key=f.key,
                )
            )
    return out


# 2025 SS wage base; editable as part of firm settings in a later slice.
SS_WAGE_BASE_2025_CENTS = 176_100_00


def check_cross_field_w2(fields: Iterable, *, tax_year: int) -> list[CandidateFlag]:
    """
    Box 3 (SS wages) must be <= the annual SS wage base.
    Box 1 generally <= Box 5 (Medicare wages) — pre-tax deferrals make
    Box 1 smaller. Equality or Box 5 < Box 1 is suspicious.
    """
    if tax_year != 2025:
        # Only a rule-set for 2025 is codified in M1. Other years: skip
        # rather than guess — a wrong year-specific ceiling is worse than none.
        return []
    by_key = {f.key: f for f in fields}
    out: list[CandidateFlag] = []

    box_3 = by_key.get("box_3_ss_wages")
    if box_3 and box_3.value_minor_units is not None and box_3.value_minor_units > SS_WAGE_BASE_2025_CENTS:
        out.append(
            CandidateFlag(
                reason="cross_field_mismatch",
                severity="warn",
                message="Box 3 exceeds 2025 Social Security wage base",
                field_key="box_3_ss_wages",
            )
        )

    box_1 = by_key.get("box_1_wages")
    box_5 = by_key.get("box_5_medicare_wages")
    if (
        box_1
        and box_5
        and box_1.value_minor_units is not None
        and box_5.value_minor_units is not None
        and box_5.value_minor_units < box_1.value_minor_units
    ):
        out.append(
            CandidateFlag(
                reason="cross_field_mismatch",
                severity="warn",
                message="Box 5 (Medicare wages) < Box 1 (wages) — unusual",
                field_key="box_5_medicare_wages",
            )
        )
    return out


def detect_duplicate(
    *,
    sha256: str,
    existing_sha256s: Iterable[str],
) -> list[CandidateFlag]:
    if sha256 in set(existing_sha256s):
        return [
            CandidateFlag(
                reason="duplicate",
                severity="warn",
                message="identical document already ingested this year",
            )
        ]
    return []


def detect_missing_dependencies(
    *,
    prior_forms: Iterable[tuple[str, str]],  # (form_kind, issuer_ref_hash)
    current_forms: Iterable[tuple[str, str]],
) -> list[CandidateFlag]:
    """
    Anything that appeared last year but has no matching current-year
    document is a missing-dependency candidate. Match key is
    (form_kind, issuer_ref_hash) — issuer_ref_hash is already a one-way
    hash of EIN / payer ID so this function never touches raw PII.
    """
    current = {(k, h) for k, h in current_forms}
    out: list[CandidateFlag] = []
    seen: set[tuple[str, str]] = set()
    for k, h in prior_forms:
        if (k, h) in seen:
            continue
        seen.add((k, h))
        if (k, h) not in current:
            out.append(
                CandidateFlag(
                    reason="missing_dependency",
                    severity="warn",
                    message=f"prior-year {k} from this issuer not yet received",
                )
            )
    return out
