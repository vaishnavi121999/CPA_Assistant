import json
from agents.legislative_radar_agent import analyze_client_boi

if __name__ == "__main__":
    client_id = "C0001"
    
    print("--- Testing Forensic Legislative BOI Radar (Feature 4) ---")
    output = analyze_client_boi(client_id)
    
    print("\n--- FINAL OUTPUT ---")
    print(json.dumps(output, indent=4))
