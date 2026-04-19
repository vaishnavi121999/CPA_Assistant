import json
import os

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "mock_data", "cpa_demo_data")

def load_data(filename):
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return {}

def calculate_income_anomaly(client_id: str, base_year: int = 2023, target_year: int = 2024) -> dict:
    """
    Feature 7: Mathematical Anomaly Engine
    Deterministically computes Year-over-Year income trajectory to flag
    clients who have blown past Safe Harbor thresholds.
    """
    tax_forms = load_data("tax_forms_index.json")
    
    # Track breakdown
    breakdown = {
        str(base_year): {"w2": 0, "1120s": 0, "1065": 0, "total": 0},
        str(target_year): {"w2": 0, "1120s": 0, "1065": 0, "total": 0}
    }
    
    # 1. Scrape W2 Wages
    for w2 in tax_forms.get("w2", []):
        if w2.get("client_id") == client_id:
            year = str(w2.get("tax_year"))
            if year in breakdown:
                breakdown[year]["w2"] += float(w2.get("wages", 0))
                breakdown[year]["total"] += float(w2.get("wages", 0))
                
    # 2. Scrape 1120S K-1 Pass-Through Flow
    for s_corp in tax_forms.get("1120s", []):
        if s_corp.get("client_id") == client_id:
            year = str(s_corp.get("tax_year"))
            if year in breakdown:
                # Assuming 100% ownership for simplicity in demo
                breakdown[year]["1120s"] += float(s_corp.get("ordinary_business_income", 0))
                breakdown[year]["total"] += float(s_corp.get("ordinary_business_income", 0))
                
    # 3. Scrape 1065 K-1 Pass-Through Flow
    for p_ship in tax_forms.get("1065", []):
        if p_ship.get("client_id") == client_id:
            year = str(p_ship.get("tax_year"))
            if year in breakdown:
                # Assuming 100% ownership for simplicity in demo
                breakdown[year]["1065"] += float(p_ship.get("ordinary_business_income", 0))
                breakdown[year]["total"] += float(p_ship.get("ordinary_business_income", 0))

    base_income = breakdown[str(base_year)]["total"]
    target_income = breakdown[str(target_year)]["total"]
    
    delta = target_income - base_income
    growth_pct = 0.0
    if base_income > 0:
        growth_pct = (delta / base_income) * 100.0
        
    # Anomaly Logic Constraint
    # Underpayment risk explodes if Y2 is significantly huge compared to Y1 base Safe Harbor
    is_anomaly = False
    if target_income > 0:
        if growth_pct > 30.0 or delta > 100000.0:
            is_anomaly = True
            
    return {
        "client_id": client_id,
        "base_year": base_year,
        "target_year": target_year,
        "base_income": base_income,
        "target_income": target_income,
        "delta": delta,
        "growth_pct": round(growth_pct, 2),
        "is_underpayment_anomaly_detected": is_anomaly,
        "detailed_breakdown": breakdown
    }
