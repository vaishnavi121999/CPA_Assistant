import json
from agents.tax_scenario_agent import generate_advisory_proposal

if __name__ == "__main__":
    print("--- Testing Deterministic Tax Scenario Engine (Feature 6) ---")
    
    # SCENARIO 1: The Cash-Rich Beast ($800k profit, $400k cash reserves)
    print("\n[SIMULATION 1] The Cash-Rich Client")
    out_1 = generate_advisory_proposal("C0001", ytd_profit=600000.0, cash_reserves=400000.0)
    print(json.dumps(out_1, indent=4))
    
    # SCENARIO 2: The Cash-Poor Trap ($800k profit, but only $50k in cash)
    print("\n[SIMULATION 2] The Cash-Poor Constraint Activation")
    out_2 = generate_advisory_proposal("C0002", ytd_profit=600000.0, cash_reserves=50000.0)
    print("Matrix applied constraint:", "C_SEP_IRA_Pivot" in out_2["mathematical_matrix"]["scenarios"])
    print(json.dumps(out_2, indent=4))
    
    # SCENARIO 3: The NOL Execution (-$50k profit)
    print("\n[SIMULATION 3] The NOL Net Loss Trap")
    out_3 = generate_advisory_proposal("C0003", ytd_profit=-50000.0, cash_reserves=100000.0)
    print("Matrix NOL trap active:", out_3["mathematical_matrix"]["is_nol_constraint_active"])
    print(json.dumps(out_3, indent=4))
