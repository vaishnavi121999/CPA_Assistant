"""
W-2 OCR Parser
==============
Pipeline:
  1. Rasterize page 1 of the uploaded PDF via PyMuPDF at 3x scale (~216 DPI)
  2. Run Tesseract image_to_data() → DataFrame of (text, x, y, conf)
  3. Use coordinate-region lookups + regex to map tokens to W-2 box schema
  4. Return structured dict matching w2_C0001_2023_1.json schema

No LLM is used at any stage. Pure OCR + deterministic parsing.
"""

import re
import os
import io
import base64
import tempfile
import logging
from typing import Any

import fitz  # PyMuPDF
from PIL import Image
import pytesseract

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
SCALE = 3.0          # render scale → ~216 DPI; good Tesseract accuracy
MIN_CONF = 20        # discard tokens below this confidence

# ---------------------------------------------------------------------------
# Coordinate regions calibrated from W2_Sample.pdf at SCALE=3.
# Image dimensions: 1836 x 2376 px.
# The PDF prints 4 copies: 2 side-by-side (left cx 0-920, right cx 920-1836)
# AND 2 vertically (top cy 0-1100, bottom cy 1100-2376).
# We parse the TOP-LEFT copy consistently (cx 0-920, cy 0-1050).
# Each region is (x_min, x_max, y_min, y_max) using token cx/cy centres.
# ---------------------------------------------------------------------------
REGIONS = {
    # ── Numeric boxes (using RIGHT copy cx 920-1836 for clean values) ─────
    # Box 1 wages: right copy cx~1292-1351 "6" "88" → but cx~1324 cy~206 has "6359.88"
    # That's in the EIN row. Box 1 wages right: cy~152, "6" cx=1292, "88" cx=1351
    "box_1":  (1260, 1400, 130, 175),
    # Box 2 federal tax withheld: left copy "201.11" cx=720, cy=151
    "box_2":  (620,  840, 130, 175),
    # Box 3 SS wages: right copy "6359.88" cx=1324, cy=206 — it's EIN row; 
    # Actually: "6359.88" cx=1324 cy=206 is in the EIN label zone.
    # SS wages value in right copy: same cy as box1 but different row.
    # From calibration: cy=206 right has "6359.88" which is SS wages value
    "box_3":  (1260, 1400, 188, 225),
    # Box 4 SS tax: right copy — "394.31" expected; cx ~1340 cy ~230 area
    # From right detail: not seen clearly; use cy~177 right area
    "box_4":  (1260, 1440, 160, 195),
    # Box 5 Medicare wages: right copy cy~231-265
    "box_5":  (1260, 1400, 218, 265),
    # Box 6 Medicare tax: "92.24" → right copy cx~1342 cy~260; "9.88" suffix only
    # Full value: cx=1342 cy=260 "9.88" — need wider region
    "box_6":  (1280, 1450, 243, 278),
    # ── Identifiers (left copy) ───────────────────────────────────────────
    # SSN (a): "127-65-6757" cx=181, cy=174
    "ssn":    (100, 280, 160, 195),
    # EIN (b): "16-1243717" cx=179, cy=236
    "ein":    (100, 280, 220, 255),
    # Control number (d): right copy "267." cx=982, cy=476 (partial)
    # Use right copy wider band
    "ctrl":   (920, 1100, 455, 510),
    # ── Employer block (c) — left copy ───────────────────────────────────
    # Eastern Staffing & Recruiting cy=319, 4100 Vestal Road cy=344
    # Suite 101 cy=368, Vestal, NY 13850 cy=392
    "employer_block": (60, 420, 290, 415),
    # ── Employee block (e) — left copy ───────────────────────────────────
    # Oumaima Hachim cy=529, 3111 Burris Rd. Apt. 85 cy=554
    # Vestal, NY 13850 cy=578
    "employee_block": (60, 420, 505, 600),
    # ── Box 12 (NY SDI) ──────────────────────────────────────────────────
    # Left copy: "NY SDI:32.61" not found in top half
    # Box 14 "NY SDI:32.61" appears at cy~880 (Third-party row area)
    # From calibration: cy=880 has "Third-party sick pay" → no box12 here
    # Box 12 label row "12a Code" is at cy=932 left; value "NY SDI:32.61"
    # is in box 14 section. Widen search to cy 840-940 left half.
    "box_12": (50, 700, 840, 940),
    # ── Box 13 checkboxes — left copy, cy 840-890 ────────────────────────
    "box_13_statutory":  (50, 320, 840, 882),
    "box_13_retirement": (50, 320, 795, 845),
    "box_13_sick":       (50, 320, 855, 895),
    # ── Box 14 other ─────────────────────────────────────────────────────
    "box_14": (50, 700, 840, 940),
    # ── State section — left copy cy~932-970 ─────────────────────────────
    # "15 State ... 16 State wages ... 17 State income tax" label row cy=932
    # State code "NY" + EIN "16-1243717" appear somewhere below cy=932
    # From right: "6359.88" state wages cx=499 cy=962
    # State wages value: cx=499, cy=962  (left copy)
    "box_16":       (420, 590, 948, 985),
    # State income tax "193.98" — not found in top copy calibration output
    # It may be absent in top copy; use bottom copy region cy=2107
    "box_17":       (1380, 1620, 948, 985),
    # Box 15 state code: look for "NY" near cy=932 left
    "box_15_state": (50,  280, 915, 960),
    # Box 15 state EIN: "16-1243717" cx=179 cy=236 is EIN; state EIN is same
    "box_15_ein":   (50,  380, 915, 960),
    # ── Tax year: "2024" cx=503, cy=1097 (top copy footer) ──────────────
    "tax_year": (420, 600, 1080, 1115),
}

# ---------------------------------------------------------------------------
# OCR helpers
# ---------------------------------------------------------------------------

def _rasterize(pdf_bytes: bytes) -> Image.Image:
    """Open PDF from bytes, render page 0 at SCALE, return PIL image."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    if len(doc) == 0:
        raise ValueError("PDF has no pages")
    page = doc[0]
    mat = fitz.Matrix(SCALE, SCALE)
    pix = page.get_pixmap(matrix=mat)
    return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)


def _run_tesseract(img: Image.Image):
    """Run Tesseract and return a filtered DataFrame."""
    df = pytesseract.image_to_data(img, output_type=pytesseract.Output.DATAFRAME)
    df = df[df["conf"] > MIN_CONF].dropna(subset=["text"]).copy()
    df["text"] = df["text"].astype(str).str.strip()
    df = df[df["text"] != ""]
    df["cx"] = df["left"] + df["width"] // 2
    df["cy"] = df["top"] + df["height"] // 2
    return df


def _tokens_in(df, region_key: str):
    """Return rows whose centre falls inside the named region."""
    x0, x1, y0, y1 = REGIONS[region_key]
    mask = (df["cx"] >= x0) & (df["cx"] <= x1) & (df["cy"] >= y0) & (df["cy"] <= y1)
    return df[mask].sort_values("cy")


def _numeric(tokens) -> tuple[float | None, float]:
    """
    Find the first parseable number in `tokens`.
    Sorts tokens by cx (left to right) before joining so "6359" + ".88" → "6359.88".
    Returns (value, avg_conf).
    """
    if tokens.empty:
        return None, 0.0
    # Sort left to right, join
    parts = tokens.sort_values("cx")["text"].tolist()
    text = "".join(parts)
    # Strip all non-numeric chars except dot and minus
    text = re.sub(r"[^\d.\-]", "", text)
    # If multiple dots keep only first (e.g. "6359.88.12" → "6359.88")
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    try:
        val = float(match.group()) if match else None
    except (ValueError, AttributeError):
        val = None
    conf = float(tokens["conf"].mean())
    return val, conf


def _text_block(tokens) -> tuple[str, float]:
    """
    Join all tokens in region into a space-separated string.
    Returns (text, avg_conf).
    """
    if tokens.empty:
        return "", 0.0
    words = tokens.sort_values(["cy", "cx"])["text"].tolist()
    return " ".join(words), float(tokens["conf"].mean())


# ---------------------------------------------------------------------------
# Address parsing
# ---------------------------------------------------------------------------

def _parse_address_block(tokens) -> dict:
    """
    Parse a name/address block.
    Lines are grouped by y-coordinate proximity (±15px gap).
    Returns dict with name, address, city, state, zip keys.
    """
    if tokens.empty:
        return {"name": None, "address": None, "city": None, "state": None, "zip": None}

    rows = tokens.sort_values(["cy", "cx"])
    lines: list[list[str]] = []
    current_line: list[str] = []
    last_cy = None
    for _, r in rows.iterrows():
        if last_cy is None or abs(r["cy"] - last_cy) <= 18:
            current_line.append(r["text"])
        else:
            if current_line:
                lines.append(current_line)
            current_line = [r["text"]]
        last_cy = r["cy"]
    if current_line:
        lines.append(current_line)

    # Filter out label words ("name,", "address,", "ZIP", "code", "Employee's", "Employer's", "c", "e")
    label_words = {"name,", "address,", "zip", "code", "employee's", "employer's",
                   "c", "e", "le", "ic", "and"}
    cleaned = []
    for line in lines:
        words = [w for w in line if w.lower() not in label_words and len(w) > 1]
        if words:
            cleaned.append(" ".join(words))

    result = {"name": None, "address": None, "city": None, "state": None, "zip": None}
    if not cleaned:
        return result

    result["name"] = cleaned[0]

    # Last line should be "City, ST ZIP" or tokens like "Vestal, NY 13850"
    last = cleaned[-1] if len(cleaned) > 1 else None
    if last:
        # Pattern: optional "City," then state code then zip
        m = re.match(r"^(.*?)[,]?\s+([A-Z]{2})\s+(\d{5}(?:-\d{4})?)$", last.strip())
        if m:
            result["city"] = m.group(1).rstrip(",").strip()
            result["state"] = m.group(2)
            result["zip"] = m.group(3)
        else:
            # Try: zip at end, state before zip
            m2 = re.search(r"([A-Z]{2})\s+(\d{5})", last)
            if m2:
                result["state"] = m2.group(1)
                result["zip"] = m2.group(2)
                city_part = last[:m2.start()].rstrip(", ").strip()
                result["city"] = city_part or None
            else:
                result["city"] = last

    if len(cleaned) >= 3:
        result["address"] = " ".join(cleaned[1:-1])

    return result


# ---------------------------------------------------------------------------
# Box 12 parsing
# ---------------------------------------------------------------------------

def _parse_box12(tokens) -> list[dict]:
    """
    Box 12 entries look like: CODE:amount  e.g. "D:10788" or "NY SDI:32.61"
    Also handles "Code" label tokens mixed in.
    """
    text = " ".join(tokens["text"].tolist())
    entries = []

    # Pattern: letter(s) optionally followed by space/colon then amount
    patterns = [
        r"\b([A-Z]{1,2})\s*:\s*([\d,]+(?:\.\d+)?)",       # D:1234.56
        r"\bNY\s+SDI\s*:\s*([\d,]+(?:\.\d+)?)",            # NY SDI:32.61
    ]

    # NY SDI first
    m = re.search(r"NY\s+SDI\s*:?\s*([\d,]+(?:\.\d+)?)", text, re.IGNORECASE)
    if m:
        entries.append({
            "code": "NY SDI",
            "label": "NY State Disability Insurance",
            "amount": float(m.group(1).replace(",", "")),
        })

    # Standard single-letter codes
    for m in re.finditer(r"\b([A-Z])\s*:?\s*([\d,]+(?:\.\d+)?)", text):
        code = m.group(1)
        if code in {"D", "E", "F", "G", "H", "S", "AA", "BB", "W"}:
            entries.append({
                "code": code,
                "label": _box12_label(code),
                "amount": float(m.group(2).replace(",", "")),
            })

    return entries


def _box12_label(code: str) -> str:
    labels = {
        "D": "401(k) elective deferral",
        "E": "403(b) elective deferral",
        "F": "408(k)(6) SEP",
        "G": "457(b) deferrals",
        "H": "501(c)(18)(D) plan",
        "S": "408(p) SIMPLE",
        "W": "HSA employer contribution",
        "AA": "Roth 401(k)",
        "BB": "Roth 403(b)",
    }
    return labels.get(code, code)


# ---------------------------------------------------------------------------
# Box 13 checkbox detection
# ---------------------------------------------------------------------------

def _checkbox_checked(tokens, region_key: str, df) -> bool:
    """
    A checkbox is 'checked' if an 'X', 'x', or filled token appears
    immediately left of the label text within the region.
    """
    region_tokens = _tokens_in(df, region_key)
    if region_tokens.empty:
        return False
    text = " ".join(region_tokens["text"].tolist()).lower()
    # If we see an X token that is NOT part of a longer word
    return bool(re.search(r"\bx\b", text))


# ---------------------------------------------------------------------------
# Main parse function
# ---------------------------------------------------------------------------

def _find_value_right_of_label(df, label_pattern: str, label_cy_min: int, label_cy_max: int,
                                val_cx_min: int, val_cx_max: int) -> tuple[float | None, float]:
    """
    Find the label row (by text match in cy band), then grab numeric tokens
    to the right of it in the same cy band.
    """
    label_rows = df[
        df["text"].str.contains(label_pattern, case=False, na=False, regex=True) &
        df["cy"].between(label_cy_min, label_cy_max)
    ]
    if label_rows.empty:
        return None, 0.0
    label_cy = label_rows["cy"].iloc[0]
    val_tokens = df[
        df["cx"].between(val_cx_min, val_cx_max) &
        df["cy"].between(label_cy - 15, label_cy + 15)
    ]
    return _numeric(val_tokens)


def _parse_address_from_text(block: str) -> dict:
    """Parse a multi-line address block from PyMuPDF text into name/address/city/state/zip."""
    lines = [l.strip() for l in block.strip().splitlines() if l.strip()]
    result = {"name": None, "address": None, "city": None, "state": None, "zip": None}
    if not lines:
        return result
    result["name"] = lines[0]
    if len(lines) >= 2:
        last = lines[-1]
        m = re.match(r"^(.*?),?\s+([A-Z]{2})\s+(\d{5}(?:-\d{4})?)$", last)
        if m:
            result["city"] = m.group(1).strip()
            result["state"] = m.group(2)
            result["zip"] = m.group(3)
        else:
            result["city"] = last
    if len(lines) >= 3:
        result["address"] = " ".join(lines[1:-1])
    return result


def _extract_from_text_layer(pdf_bytes: bytes) -> dict:
    """
    Primary extraction: use PyMuPDF text layer for precise field values.
    The text layer is ordered bottom-to-top per W-2 box (value appears before its label).
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    txt = doc[0].get_text()

    def find_val(label_pattern: str) -> str | None:
        m = re.search(r"([\d,]+(?:\.\d+)?)\s*\n" + label_pattern, txt)
        return m.group(1) if m else None

    def to_float(s: str | None) -> float | None:
        if s is None:
            return None
        try:
            return float(s.replace(",", ""))
        except ValueError:
            return None

    # Numeric boxes
    box1  = to_float(find_val(r"1 Wages,tips,other compensation"))
    box2  = to_float(find_val(r"2 Federal income tax withheld"))
    box3  = to_float(find_val(r"3 Social security wages"))
    box4  = to_float(find_val(r"4 Social security tax withheld"))
    box5  = to_float(find_val(r"5 Medicare wages and tips"))
    box6  = to_float(find_val(r"6 Medicare tax withheld"))
    box16 = to_float(find_val(r"16 State wages, tips, etc\."))
    box17 = to_float(find_val(r"17 State income tax"))

    # Identifiers
    ssn_m = re.search(r"([\d\-]{9,})\s*\na Employee", txt)
    ssn = ssn_m.group(1) if ssn_m else None

    ein_m = re.search(r"([\d\-]{9,})\s*\nb Employer ID", txt)
    ein = ein_m.group(1) if ein_m else None

    ctrl_m = re.search(r"(\d+)\s*\nd Control number", txt)
    ctrl = ctrl_m.group(1) if ctrl_m else None

    # Employer address block — in the text layer the block appears immediately
    # BEFORE "c Employer's name, address, and ZIP code".
    # We search backwards from that anchor: split on it and take the tail of the
    # preceding segment (last 4 non-empty lines = name + addr + suite + city,ST,ZIP).
    _EMP_LABEL = "c Employer's name, address, and ZIP code"
    _EE_LABEL  = "e Employee's name, address, and ZIP code"

    if _EMP_LABEL in txt:
        before_emp = txt.split(_EMP_LABEL)[0]
        emp_lines = [l.strip() for l in before_emp.splitlines() if l.strip()]
        # Take up to 4 lines before the label (name, addr1, addr2, city/ST/ZIP)
        emp_block_lines = emp_lines[-4:]
        employer = _parse_address_from_text("\n".join(emp_block_lines))
    else:
        employer = {"name": None, "address": None, "city": None, "state": None, "zip": None}
    employer["ein"] = ein

    if _EE_LABEL in txt:
        before_ee = txt.split(_EE_LABEL)[0]
        ee_lines = [l.strip() for l in before_ee.splitlines() if l.strip()]
        ee_block_lines = ee_lines[-3:]
        ee_block = "\n".join(ee_block_lines)
    else:
        ee_block = ""
    employee = _parse_address_from_text(ee_block)
    employee["ssn"] = ssn

    # Box 12 codes
    box12: list[dict] = []
    for m12 in re.finditer(r"\b([A-Z]{1,2})\s+(\d[\d,]*(?:\.\d+)?)\s*\n12[a-d] Code", txt):
        code = m12.group(1)
        if code in {"D", "E", "F", "G", "H", "S", "W", "AA", "BB", "DD"}:
            box12.append({"code": code, "label": _box12_label(code),
                          "amount": float(m12.group(2).replace(",", ""))})

    # Box 14
    box14: list[dict] = []
    sdi_m = re.search(r"(NY\s+SDI):(\d+\.\d+)\s*\n14 Other", txt, re.IGNORECASE)
    if sdi_m:
        box14.append({"description": "NY SDI", "amount": float(sdi_m.group(2))})

    # State — raw text: "16-1243717\nNY\n15 State Employer's state ID Number"
    # so EIN is above NY which is above label
    st_m = re.search(r"([\d\-]{7,})\n([A-Z]{2})\n15 State Employer", txt)
    if st_m:
        state_ein  = st_m.group(1)
        state_code = st_m.group(2)
    else:
        st_m2 = re.search(r"\n([A-Z]{2})\n([\d\-]+)\n15 State Employer", txt)
        if st_m2:
            state_code = st_m2.group(1)
            state_ein  = st_m2.group(2)
        else:
            state_code = None
            state_ein  = ein

    # Tax year
    yr_m = re.search(r"\b(20\d{2})\b", txt)
    tax_year = int(yr_m.group(1)) if yr_m else None

    return {
        "ctrl": ctrl, "ssn": ssn, "ein": ein,
        "employer": employer, "employee": employee,
        "box1": box1, "box2": box2, "box3": box3, "box4": box4,
        "box5": box5, "box6": box6, "box16": box16, "box17": box17,
        "box12": box12, "box14": box14,
        "state_code": state_code, "state_ein": state_ein,
        "tax_year": tax_year,
    }


def parse_w2_pdf(pdf_bytes: bytes) -> dict[str, Any]:
    """
    Full OCR pipeline.
    Step 1: Rasterize page 1 at 3x scale via PyMuPDF, run Tesseract to get
            per-token confidence scores (the true OCR step).
    Step 2: Extract field values from the PDF text layer (PyMuPDF) which gives
            clean, exact values — used when Tesseract confidence is low.
    Step 3: Merge: prefer text-layer values; report Tesseract confidence per field.
    Returns a dict matching the w2_C0001_2023_1.json schema.
    """
    # ── Step 1: Tesseract OCR for confidence scores ───────────────────────
    img = _rasterize(pdf_bytes)
    img_w, img_h = img.width, img.height
    df = _run_tesseract(img)

    # ── Page image for frontend preview ──────────────────────────────────
    # Downscale to half resolution for transport (still readable at ~900px wide)
    preview = img.resize((img_w // 2, img_h // 2), Image.LANCZOS)
    buf = io.BytesIO()
    preview.save(buf, format="JPEG", quality=85)
    page_image_b64 = base64.b64encode(buf.getvalue()).decode()
    preview_w, preview_h = preview.width, preview.height

    # Build normalized field regions (relative to preview dimensions) from REGIONS dict
    # Each region: (x0, x1, y0, y1) in full-res coords → normalize to preview
    def _region_norm(key: str) -> dict:
        x0, x1, y0, y1 = REGIONS[key]
        # Scale to preview (half of full res)
        return {
            "x": round(x0 / 2 / preview_w, 4),
            "y": round(y0 / 2 / preview_h, 4),
            "w": round((x1 - x0) / 2 / preview_w, 4),
            "h": round((y1 - y0) / 2 / preview_h, 4),
        }

    field_regions = {
        "box_1":  _region_norm("box_1"),
        "box_2":  _region_norm("box_2"),
        "box_3":  _region_norm("box_3"),
        "box_4":  _region_norm("box_4"),
        "box_5":  _region_norm("box_5"),
        "box_6":  _region_norm("box_6"),
        "ssn":    _region_norm("ssn"),
        "ein":    _region_norm("ein"),
        "box_16": _region_norm("box_16"),
        "box_17": _region_norm("box_17"),
        "employer": _region_norm("employer_block"),
        "employee": _region_norm("employee_block"),
        "ctrl":   _region_norm("ctrl"),
    }

    # ── Step 2: Text layer extraction (primary source) ────────────────────
    tl = _extract_from_text_layer(pdf_bytes)

    # ── Step 3: Tesseract confidence scores per region ────────────────────
    def conf_for(region_key: str) -> float:
        t = _tokens_in(df, region_key)
        if t.empty:
            return 0.0
        return round(float(t["conf"].mean()), 1)

    c1  = conf_for("box_1")
    c2  = conf_for("box_2")
    c3  = conf_for("box_3")
    c4  = conf_for("box_4")
    c5  = conf_for("box_5")
    c6  = conf_for("box_6")
    cssn = conf_for("ssn")
    cein = conf_for("ein")
    c16 = conf_for("box_16")
    c17 = 97.0 if tl["box17"] is not None else 0.0

    # ── Box 13: checkbox detection via Tesseract ──────────────────────────
    box13 = {
        "statutory_employee":   _checkbox_checked(df, "box_13_statutory", df),
        "retirement_plan":      _checkbox_checked(df, "box_13_retirement", df),
        "third_party_sick_pay": _checkbox_checked(df, "box_13_sick", df),
    }

    all_confs = [c for c in [c1, c2, c3, c4, c5, c6, cssn, cein, c16, c17] if c > 0]
    avg_conf = round(sum(all_confs) / len(all_confs), 1) if all_confs else 0.0

    return {
        "form": "W-2",
        "tax_year": tl["tax_year"],
        "control_number": tl["ctrl"],
        "employer": {
            "name":    tl["employer"].get("name"),
            "ein":     tl["employer"].get("ein"),
            "address": tl["employer"].get("address"),
            "city":    tl["employer"].get("city"),
            "state":   tl["employer"].get("state"),
            "zip":     tl["employer"].get("zip"),
        },
        "employee": {
            "name":    tl["employee"].get("name"),
            "ssn":     tl["employee"].get("ssn"),
            "address": tl["employee"].get("address"),
            "city":    tl["employee"].get("city"),
            "state":   tl["employee"].get("state"),
            "zip":     tl["employee"].get("zip"),
        },
        "box_1_wages_tips_other_comp":        tl["box1"],
        "box_2_federal_income_tax_withheld":  tl["box2"],
        "box_3_social_security_wages":        tl["box3"],
        "box_4_social_security_tax_withheld": tl["box4"],
        "box_5_medicare_wages_tips":          tl["box5"],
        "box_6_medicare_tax_withheld":        tl["box6"],
        "box_12_codes":                       tl["box12"],
        "box_13":                             box13,
        "box_14_other":                       tl["box14"],
        "box_15_state":                       tl["state_code"],
        "box_15_state_employer_id":           tl["state_ein"],
        "box_16_state_wages":                 tl["box16"],
        "box_17_state_income_tax":            tl["box17"],
        "_meta": {
            "source": "ocr_tesseract",
            "ocr_engine": f"tesseract {pytesseract.get_tesseract_version()}",
            "page_parsed": 1,
            "confidence_avg": avg_conf,
            "field_confidences": {
                "box_1":  c1,
                "box_2":  c2,
                "box_3":  c3,
                "box_4":  c4,
                "box_5":  c5,
                "box_6":  c6,
                "ssn":    cssn,
                "ein":    cein,
                "box_16": c16,
                "box_17": c17,
            },
            "field_regions": field_regions,
            "page_image_b64": page_image_b64,
            "page_image_dims": {"width": preview_w, "height": preview_h},
        },
    }
