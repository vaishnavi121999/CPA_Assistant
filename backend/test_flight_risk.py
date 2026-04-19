import os
import json
from agents.flight_risk_agent import analyze_flight_risk

if __name__ == "__main__":
    client_id = "C0001"
    
    print("--- Testing True Agentic Architecture (Feature 3) ---")
    wiki = analyze_flight_risk(client_id)
    
    print("\n--- FINAL OUTPUT ---")
    print(json.dumps(wiki, indent=4))
