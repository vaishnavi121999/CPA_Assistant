import os
import json

def calculate_marginal_tax(profit: float) -> float:
    """
    Simplified 2024 Corporate/Pass-Through blended bracket simulation.
    Real systems would use exact IRS schedules.
    """
    if profit <= 0: return 0.0
    if profit < 100000: return profit * 0.15
    if profit < 300000: return (100000 * 0.15) + ((profit - 100000) * 0.24)
    return (100000 * 0.15) + (200000 * 0.24) + ((profit - 300000) * 0.32)

def generate_tax_simulations(ytd_profit: float, cash_reserves: float) -> dict:
    """
    The Mathematical Beast. Deterministic Scenario Generator.
    Applies aggressive constraint algorithms.
    """
    # 1. Annualized Projection (assuming YTD is Q3)
    eoy_profit_projection = ytd_profit * 1.33
    
    # --- CONSTRAINT PIPELINE ---
    
    # EDGE CASE 1: The NOL Trap (Net Operating Loss)
    if eoy_profit_projection <= 0:
        return {
            "is_nol_constraint_active": True,
            "projected_eoy_profit": eoy_profit_projection,
            "scenarios": {
                "A_Status_Quo": {"tax_liability": 0.0, "description": "Baseline Net Loss"},
                "B_NOL_Optimization": {"tax_liability": 0.0, "description": "Formally structure loss to carryforward and offset future years."}
            }
        }
    
    base_tax = calculate_marginal_tax(eoy_profit_projection)
    
    scenarios = {
        "A_Status_Quo": {
            "net_income": eoy_profit_projection,
            "tax_liability": base_tax,
            "description": "Baseline projection if no action taken."
        }
    }
    
    # EDGE CASE 2: Section 179 Viability
    # Sec 179 requires profit to offset. We simulate a $75k CapEx.
    capex_amount = 75000.0
    if eoy_profit_projection > capex_amount:
        new_income = eoy_profit_projection - capex_amount
        new_tax = calculate_marginal_tax(new_income)
        scenarios["B_Accelerated_Depreciation"] = {
            "net_income": new_income,
            "tax_liability": new_tax,
            "tax_savings": base_tax - new_tax,
            "cash_outlay_required": capex_amount,
            "description": f"Purchase ${capex_amount:,.2f} of qualified equipment in Q4."
        }
        
    # EDGE CASE 3: Cash Balance / DB Plan Constraints
    # DB Plans require massive liquidity. We simulate $120k shelter.
    cbp_amount = 120000.0
    if eoy_profit_projection > 300000 and float(cash_reserves) > 150000.0:
        new_income = eoy_profit_projection - cbp_amount
        new_tax = calculate_marginal_tax(new_income)
        scenarios["C_Cash_Balance_Plan"] = {
            "net_income": new_income,
            "tax_liability": new_tax,
            "tax_savings": base_tax - new_tax,
            "cash_outlay_required": cbp_amount,
            "description": f"Fund Defined Benefit plan with ${cbp_amount:,.2f}."
        }
    else:
        # PIVOT IF LIQUIDITY IS LOW (The Cash-Poor Trap)
        sep_amount = 69000.0 # 2024 IRS SEP Limit
        new_income = max(0, eoy_profit_projection - sep_amount)
        new_tax = calculate_marginal_tax(new_income)
        scenarios["C_SEP_IRA_Pivot"] = {
            "net_income": new_income,
            "tax_liability": new_tax,
            "tax_savings": base_tax - new_tax,
            "cash_outlay_required": sep_amount,
            "description": f"Liquidity contrained. Substituting DB Plan with max SEP-IRA funding of ${sep_amount:,.2f}."
        }
        
    return {
        "is_nol_constraint_active": False,
        "projected_eoy_profit": eoy_profit_projection,
        "scenarios": scenarios
    }
