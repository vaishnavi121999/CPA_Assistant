import os
import json
from agents.ghost_agent import generate_client_wiki

if __name__ == "__main__":
    # Test on C0001 (Harborlight Associates)
    client_id = "C0001"
    
    print(f"--- Running Ghost Agent for Client {client_id} ---")
    print("Initiating OpenAI completion sequence over transcripts and emails...\n")
    
    wiki = generate_client_wiki(client_id)
    
    print(json.dumps(wiki, indent=4))
