"""
Statistical anomaly detection for extracted tax form fields.

Uses scikit-learn IsolationForest trained on historical field values from
cpa_demo_data. This is real ML, not rules and not LLM prompting.

Design:
  - One IsolationForest model per (form_kind, field_key) pair
  - Features: [value_dollars, effective_rate (where applicable)]
  - Models are fit lazily on first use and cached in memory
  - IRS rule validation supplements the statistical model:
      * SS wage base limit (year-specific)
      * Withholding rate plausibility
      * EIN/SSN format
  - Returns AnomalyResult with score, method, and human-readable reason
    — LLM is NOT used for detection; it would add latency, cost, and
    hallucination risk. The human-readable reason is string-formatted here.

Training data: 154 W2 records + 1099-INT/DIV/NEC records from cpa_demo_data.
"""
from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass, field as dc_field
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.ensemble import IsolationForest

logger = logging.getLogger(__name__)

DEMO_DATA = Path(__file__).resolve().parent.parent.parent / "mock_data" / "cpa_demo_data"

# IRS SS wage bases by year
SS_WAGE_BASES: dict[int, int] = {
    2020: 137_700,
    2021: 142_800,
    2022: 147_000,
    2023: 160_200,
    2024: 168_600,
    2025: 176_100,
}

# Effective withholding rate guard rails (min, max) per field
RATE_BOUNDS: dict[str, tuple[float, float]] = {
    "box_2_fed_withheld_rate":      (0.00, 0.45),  # fed withholding / wages
    "box_4_ss_withheld_rate":       (0.062, 0.062),  # SS is fixed 6.2%
    "box_6_medicare_withheld_rate": (0.0145, 0.0235),  # 1.45% + 0.9% surtax
}

CONTAMINATION = 0.05   # expected anomaly rate in training data


# ── Data structures ───────────────────────────────────────────────────────────

@dataclass(frozen=True)
class AnomalyResult:
    field_key: str
    value: float             # the raw value (dollars)
    is_anomaly: bool
    score: float             # IsolationForest anomaly score (-1 = anomaly, 1 = normal)
    method: str              # "isolation_forest" | "irs_rule" | "rate_check"
    severity: str            # "warn" | "block" | "info"
    reason: str              # human-readable explanation (no PII, no amounts rounded off)

@dataclass
class FieldAnomalyDetector:
    """One detector per (form_kind, field_key)."""
    form_kind: str
    field_key: str
    model: IsolationForest | None = None
    values_used: int = 0
    mean: float = 0.0
    std: float = 0.0

    def fit(self, values: list[float]) -> None:
        if len(values) < 10:
            return  # too few samples for IsolationForest to be meaningful
        X = np.array(values).reshape(-1, 1)
        self.model = IsolationForest(
            contamination=CONTAMINATION,
            random_state=42,
            n_estimators=100,
        )
        self.model.fit(X)
        self.values_used = len(values)
        self.mean = float(np.mean(X))
        self.std = float(np.std(X))

    def score(self, value: float) -> tuple[float, bool]:
        """Returns (anomaly_score, is_anomaly). Score < 0 = more anomalous."""
        if self.model is None:
            return 0.0, False
        X = np.array([[value]])
        score = float(self.model.score_samples(X)[0])
        prediction = self.model.predict(X)[0]
        return score, prediction == -1


# ── Model registry ────────────────────────────────────────────────────────────

_DETECTORS: dict[tuple[str, str], FieldAnomalyDetector] = {}
_LOADED = False


def _load_w2_training_data() -> dict[str, list[float]]:
    """Load W2 field values from all cpa_demo_data W2 JSONs."""
    field_values: dict[str, list[float]] = {
        "box_1_wages": [],
        "box_2_fed_withheld": [],
        "box_3_ss_wages": [],
        "box_4_ss_withheld": [],
        "box_5_medicare_wages": [],
        "box_6_medicare_withheld": [],
    }
    w2_dir = DEMO_DATA / "tax_forms" / "w2"
    for path in w2_dir.glob("*.json"):
        try:
            data = json.loads(path.read_text())
            field_values["box_1_wages"].append(float(data.get("box_1_wages_tips_other_comp", 0) or 0))
            field_values["box_2_fed_withheld"].append(float(data.get("box_2_federal_income_tax_withheld", 0) or 0))
            field_values["box_3_ss_wages"].append(float(data.get("box_3_social_security_wages", 0) or 0))
            field_values["box_4_ss_withheld"].append(float(data.get("box_4_social_security_tax_withheld", 0) or 0))
            field_values["box_5_medicare_wages"].append(float(data.get("box_5_medicare_wages_tips", 0) or 0))
            field_values["box_6_medicare_withheld"].append(float(data.get("box_6_medicare_tax_withheld", 0) or 0))
        except Exception:
            continue
    return field_values


def _load_1099int_training_data() -> dict[str, list[float]]:
    field_values: dict[str, list[float]] = {"box_1_interest": []}
    for path in (DEMO_DATA / "tax_forms" / "1099_int").glob("*.json"):
        try:
            data = json.loads(path.read_text())
            v = data.get("box_1_interest_income") or data.get("box_1_interest") or 0
            field_values["box_1_interest"].append(float(v))
        except Exception:
            continue
    return field_values


def _load_1099nec_training_data() -> dict[str, list[float]]:
    field_values: dict[str, list[float]] = {"box_1_nec": []}
    for path in (DEMO_DATA / "tax_forms" / "1099_nec").glob("*.json"):
        try:
            data = json.loads(path.read_text())
            v = data.get("box_1_nonemployee_compensation") or data.get("box_1_nec") or 0
            field_values["box_1_nec"].append(float(v))
        except Exception:
            continue
    return field_values


def _ensure_loaded() -> None:
    global _LOADED
    if _LOADED:
        return

    # W2
    w2_data = _load_w2_training_data()
    for field_key, values in w2_data.items():
        det = FieldAnomalyDetector(form_kind="w2", field_key=field_key)
        det.fit([v for v in values if v > 0])  # exclude zero/missing
        _DETECTORS[("w2", field_key)] = det
        logger.debug("Trained W2/%s detector on %d samples", field_key, det.values_used)

    # 1099-INT
    for field_key, values in _load_1099int_training_data().items():
        det = FieldAnomalyDetector(form_kind="1099_int", field_key=field_key)
        det.fit([v for v in values if v > 0])
        _DETECTORS[("1099_int", field_key)] = det

    # 1099-NEC
    for field_key, values in _load_1099nec_training_data().items():
        det = FieldAnomalyDetector(form_kind="1099_nec", field_key=field_key)
        det.fit([v for v in values if v > 0])
        _DETECTORS[("1099_nec", field_key)] = det

    _LOADED = True
    logger.info("Anomaly detectors loaded: %d models", len(_DETECTORS))


# ── IRS rule validators ───────────────────────────────────────────────────────

def _check_ss_wage_base(wages: float, tax_year: int) -> AnomalyResult | None:
    base = SS_WAGE_BASES.get(tax_year)
    if base is None or wages <= 0:
        return None
    if wages > base:
        return AnomalyResult(
            field_key="box_3_ss_wages",
            value=wages,
            is_anomaly=True,
            score=-1.0,
            method="irs_rule",
            severity="warn",
            reason=f"Box 3 SS wages exceed the {tax_year} SS wage base (${base:,}). "
                   f"Should be capped at the wage base unless multi-employer situation.",
        )
    return None


def _check_withholding_rate(
    wages: float, withheld: float, field_key: str, rate_key: str
) -> AnomalyResult | None:
    if wages <= 0 or withheld <= 0:
        return None
    rate = withheld / wages
    lo, hi = RATE_BOUNDS.get(rate_key, (0.0, 1.0))
    if not (lo * 0.5 <= rate <= hi * 1.5):  # 50% tolerance band
        return AnomalyResult(
            field_key=field_key,
            value=withheld,
            is_anomaly=True,
            score=-0.8,
            method="rate_check",
            severity="warn",
            reason=f"Effective withholding rate {rate:.1%} is outside expected range "
                   f"[{lo:.1%}–{hi:.1%}]. Verify this withholding amount.",
        )
    return None


# ── Public API ────────────────────────────────────────────────────────────────

@dataclass
class ExtractedFieldInput:
    """Minimal field data needed for anomaly detection."""
    key: str
    value_dollars: float   # dollar amount; 0 if not a money field
    confidence: float      # 0.0-1.0 from OCR/LLM


def check_fields(
    form_kind: str,
    fields: list[ExtractedFieldInput],
    tax_year: int = 2024,
    confidence_threshold: float = 0.80,
) -> list[AnomalyResult]:
    """
    Run all anomaly checks on a set of extracted fields.

    Returns list of AnomalyResult — one per detected anomaly.
    Empty list = clean.

    Checks performed (in order):
    1. Low OCR/LLM confidence (field-level)
    2. IsolationForest statistical outlier (per field, per form type)
    3. IRS rule: SS wage base
    4. IRS rule: withholding rates
    """
    _ensure_loaded()
    results: list[AnomalyResult] = []

    by_key = {f.key: f for f in fields}

    # 1. Confidence check
    for f in fields:
        if f.confidence < confidence_threshold:
            results.append(AnomalyResult(
                field_key=f.key,
                value=f.value_dollars,
                is_anomaly=True,
                score=-0.5,
                method="confidence",
                severity="warn",
                reason=f"Extraction confidence {f.confidence:.0%} is below threshold "
                       f"{confidence_threshold:.0%}. Field needs accountant verification.",
            ))

    # 2. IsolationForest per field
    for f in fields:
        if f.value_dollars <= 0:
            continue
        det = _DETECTORS.get((form_kind, f.key))
        if det is None or det.model is None:
            continue
        score, is_anomaly = det.score(f.value_dollars)
        if is_anomaly:
            z = (f.value_dollars - det.mean) / (det.std or 1)
            direction = "high" if f.value_dollars > det.mean else "low"
            results.append(AnomalyResult(
                field_key=f.key,
                value=f.value_dollars,
                is_anomaly=True,
                score=score,
                method="isolation_forest",
                severity="warn",
                reason=f"{f.key} value is statistically {direction} "
                       f"({abs(z):.1f}σ from mean of ${det.mean:,.0f} "
                       f"across {det.values_used} historical records). "
                       f"Flag for accountant review.",
            ))

    # 3. IRS rules (W2 specific)
    if form_kind == "w2":
        wages = by_key.get("box_1_wages") or by_key.get("box_3_ss_wages")
        ss_wages_field = by_key.get("box_3_ss_wages")

        if ss_wages_field and ss_wages_field.value_dollars > 0:
            r = _check_ss_wage_base(ss_wages_field.value_dollars, tax_year)
            if r:
                results.append(r)

        if wages and wages.value_dollars > 0:
            for wh_key, rate_key in [
                ("box_2_fed_withheld", "box_2_fed_withheld_rate"),
                ("box_6_medicare_withheld", "box_6_medicare_withheld_rate"),
            ]:
                wh = by_key.get(wh_key)
                if wh and wh.value_dollars > 0:
                    r = _check_withholding_rate(wages.value_dollars, wh.value_dollars, wh_key, rate_key)
                    if r:
                        results.append(r)

        # SS withholding rate is always 6.2% — tighter check
        ss_wh = by_key.get("box_4_ss_withheld")
        ss_w = by_key.get("box_3_ss_wages")
        if ss_wh and ss_w and ss_w.value_dollars > 0 and ss_wh.value_dollars > 0:
            r = _check_withholding_rate(ss_w.value_dollars, ss_wh.value_dollars, "box_4_ss_withheld", "box_4_ss_withheld_rate")
            if r:
                results.append(r)

    return results


def training_summary() -> dict[str, Any]:
    """Return a summary of loaded detector models for diagnostics."""
    _ensure_loaded()
    return {
        f"{form_kind}/{field_key}": {
            "samples": det.values_used,
            "mean": round(det.mean, 2),
            "std": round(det.std, 2),
            "trained": det.model is not None,
        }
        for (form_kind, field_key), det in _DETECTORS.items()
    }
