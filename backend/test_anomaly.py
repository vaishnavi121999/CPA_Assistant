import json
from agents.penalty_radar_agent import execute_penalty_radar

if __name__ == "__main__":
    print("--- Testing F7: Estimated Tax Penalty Radar ---")
    
    # We will test two clients. 
    # C0004 has wages jumping from 237k to 102k (drop, shouldn't flag underpayment risk from spikes)
    # Wait, let's look at C0045: 2023 W2 wages 474k -> 2024 wages 871k (Massive spike!)
    
    print("\n[Client C0004] - Checking for anomaly (expected Drop/No Risk)")
    res1 = execute_penalty_radar("C0004")
    print(json.dumps(res1, indent=4))
    
    print("\n[Client C0045] - Checking for anomaly (expected Massive Spike / Risk)")
    res2 = execute_penalty_radar("C0045")
    if "advisory" in res2:
        print(f"\nExecutive Summary: {res2['advisory']['executive_summary']}")
        print(f"\nEmail Draft:\n{res2['advisory']['client_email_draft']}")
    else:
        print(json.dumps(res2, indent=4))
