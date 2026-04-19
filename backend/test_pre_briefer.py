import os
import json
from agents.pre_briefer_agent import generate_meeting_brief

if __name__ == "__main__":
    # Test on C0001
    client_id = "C0001"
    
    print(f"--- Running Meeting Pre-Briefer for Client {client_id} ---")
    print("Initiating Anthropic LLM abstraction over CRM, meetings, and emails...\n")
    
    wiki = generate_meeting_brief(client_id)
    
    print(json.dumps(wiki, indent=4))
