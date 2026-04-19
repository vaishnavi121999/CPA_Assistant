def evaluate_fincen_exemption(client_id: str, employee_count: int, gross_revenue: float, entity_type: str) -> dict:
    """
    Called by the AI Agent.
    Evaluates FinCEN BOI exemptions deterministically.
    Burden of proof is on the enterprise to prove exemption.
    """
    
    # Non-profits and sole proprietorships are generally exempt/out of scope
    if entity_type in ["Non-Profit", "Sole Proprietorship"]:
        return {
            "status": "EXEMPT",
            "reason": f"Entity type '{entity_type}' is exempt from FinCEN reporting."
        }
        
    # Large operating company exemption:
    # 1. > 20 full time employees
    # 2. > $5M gross receipts
    # If missing data (0 or None), default to NOT EXEMPT (REQUIRED TO FILE).
    
    if employee_count == 0 or gross_revenue == 0:
         return {
            "status": "PENDING_ACCOUNTANT_VERIFICATION",
            "reason": "Missing exact employee count or revenue to prove exemption. Defaulting to REQUIRED."
         }
         
    if employee_count > 20 and gross_revenue > 5000000:
        return {
            "status": "EXEMPT_LARGE_OPERATING_COMPANY",
            "reason": f"Exempt: Has {employee_count} employees and ${gross_revenue:,.2f} revenue."
        }
        
    return {
         "status": "REQUIRED_TO_FILE",
         "reason": f"Not exempt: Only {employee_count} employees and ${gross_revenue:,.2f} revenue."
    }
