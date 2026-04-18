"""Flag-check unit tests. Pure functions — no DB, no Django setup needed."""
from __future__ import annotations

from dataclasses import dataclass

from agents.anomaly import (
    check_confidence,
    check_cross_field_w2,
    check_ranges,
    detect_duplicate,
    detect_missing_dependencies,
)
from agents.anomaly.checks import DEFAULT_CONFIDENCE_THRESHOLD, SS_WAGE_BASE_2025_CENTS


@dataclass
class F:
    """Minimal FieldOutput stand-in for unit tests."""

    key: str
    confidence: float = 1.0
    value_minor_units: int | None = None


def test_low_confidence_flagged_at_threshold_boundary():
    # Just below threshold → flag. Equal to threshold → no flag.
    below = F("box_1_wages", confidence=DEFAULT_CONFIDENCE_THRESHOLD - 0.01)
    equal = F("box_2_fed_withheld", confidence=DEFAULT_CONFIDENCE_THRESHOLD)
    flags = check_confidence([below, equal])
    assert len(flags) == 1
    assert flags[0].field_key == "box_1_wages"
    assert flags[0].reason == "low_confidence"


def test_range_anomaly_catches_negative_and_absurd():
    fields = [
        F("box_1_wages", value_minor_units=-1),  # negative wages → flag
        F("box_2_fed_withheld", value_minor_units=10_000 * 100),  # fine
        F("box_3_ss_wages", value_minor_units=99_999_999_99),  # implausible → flag
    ]
    flags = check_ranges("w2", fields)
    keys = {f.field_key for f in flags}
    assert keys == {"box_1_wages", "box_3_ss_wages"}


def test_range_check_noops_for_unknown_form_kind():
    assert check_ranges("k1", [F("box_1_wages", value_minor_units=-99)]) == []


def test_ss_wage_base_cap_2025():
    fields = [F("box_3_ss_wages", value_minor_units=SS_WAGE_BASE_2025_CENTS + 1)]
    flags = check_cross_field_w2(fields, tax_year=2025)
    assert any(f.reason == "cross_field_mismatch" for f in flags)


def test_ss_wage_base_silent_for_other_years():
    # We don't codify every year's base — skipping is better than guessing.
    fields = [F("box_3_ss_wages", value_minor_units=999_999_99)]
    assert check_cross_field_w2(fields, tax_year=2023) == []


def test_medicare_lt_wages_flagged():
    fields = [
        F("box_1_wages", value_minor_units=100_000_00),
        F("box_5_medicare_wages", value_minor_units=90_000_00),  # less than box 1
    ]
    flags = check_cross_field_w2(fields, tax_year=2025)
    assert any(f.field_key == "box_5_medicare_wages" for f in flags)


def test_duplicate_detection():
    assert detect_duplicate(sha256="abc", existing_sha256s=["def"]) == []
    dup = detect_duplicate(sha256="abc", existing_sha256s=["abc", "def"])
    assert len(dup) == 1 and dup[0].reason == "duplicate"


def test_missing_dependency_detects_absent_prior_year_form():
    prior = [("w2", "hash_acme"), ("1099_int", "hash_bank")]
    current = [("w2", "hash_acme")]  # 1099-INT absent this year
    flags = detect_missing_dependencies(prior_forms=prior, current_forms=current)
    assert len(flags) == 1
    assert "1099_int" in flags[0].message


def test_missing_dependency_empty_when_all_present():
    prior = [("w2", "hash_acme")]
    current = [("w2", "hash_acme"), ("1099_nec", "hash_client")]
    assert detect_missing_dependencies(prior_forms=prior, current_forms=current) == []
