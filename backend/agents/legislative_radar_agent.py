import os
import json
import anthropic
from dotenv import load_dotenv

from pipeline.boi_rules import evaluate_fincen_exemption

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))
anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "mock_data", "cpa_demo_data")

def load_data(filename):
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return []

# Python Tool implementation
def scan_firm_transcripts(client_id: str) -> dict:
    """Tool: Searches transcripts for numbers relating to employees or revenue."""
    meetings = load_data("meeting_transcripts.json")
    client_meetings = [m for m in meetings if m.get("client_id") == client_id]
    
    if not client_meetings:
        return {"transcript_data": "No transcripts found."}
        
    combined = []
    # In a real system, we'd embed and semantic search. For here, we return all text.
    for m in client_meetings:
        combined.append(f"Meeting Date {m.get('meeting_date')}: {m.get('transcript')}")
    
    return {"transcript_data": "\n\n".join(combined)}


TOOLS = [
    {
        "name": "scan_firm_transcripts",
        "description": "Scans all meeting transcripts for this client to find forensic clues about headcount/employees and gross revenue/receipts. Call this first if you don't know the client's metrics.",
        "input_schema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string"}
            },
            "required": ["client_id"]
        }
    },
    {
        "name": "evaluate_fincen_exemption",
        "description": "Evaluates the legal exemption status. If a data point is totally unknown, pass 0.",
        "input_schema": {
            "type": "object",
            "properties": {
                "employee_count": {"type": "integer", "description": "Number of employees. 0 if unknown."},
                "gross_revenue": {"type": "number", "description": "Gross revenue in dollars. 0 if unknown."},
                "entity_type": {"type": "string", "description": "e.g., S-Corporation, Non-Profit"}
            },
            "required": ["employee_count", "gross_revenue", "entity_type"]
        }
    }
]

def analyze_client_boi(client_id: str):
    """
    Orchestrator Loop.
    """
    clients = load_data("clients.json")
    client_record = next((c for c in clients if c.get("client_id") == client_id), None)
    
    if not client_record:
         return {"error": "Client not found"}

    print(f"\n[Agent Orchestrator] Initializing Legislative Radar for {client_id} ({client_record.get('entity_type')})...")
    
    messages = [
        {
            "role": "user",
            "content": f"""
            Determine the FinCEN BOI Reporting status for client {client_id}.
            Entity type is '{client_record.get('entity_type')}'.
            
            1. Use 'scan_firm_transcripts' to find their employee count and revenue.
            2. Use 'evaluate_fincen_exemption' to determine legal status.
            3. Do not hallucinate numbers. If they aren't explicit, pass 0.
            
            Return ONLY JSON in this format:
            {{
                "determined_status": "EXEMPT | REQUIRED_TO_FILE | PENDING_ACCOUNTANT_VERIFICATION",
                "evidence": "How you found the numbers",
                "action_item": "E.g., Queue $400 BOI Filing Upsell, OR Prompt accountant to ask for missing data"
            }}
            """
        }
    ]

    model = os.getenv("LLM_MODEL", "claude-3-opus-20240229")
    max_loops = 6
    loop_count = 0

    while loop_count < max_loops:
        loop_count += 1
        
        response = anthropic_client.messages.create(
            model=model,
            max_tokens=1000,
            tools=TOOLS,
            messages=messages
        )
        
        if response.stop_reason == "tool_use":
            for content_block in response.content:
                if content_block.type == "tool_use":
                    t_name = content_block.name
                    t_input = content_block.input
                    t_id = content_block.id
                    
                    print(f"  [Agent Action] Calling forensic tool: {t_name} with {t_input}")
                    
                    if t_name == "scan_firm_transcripts":
                        res = scan_firm_transcripts(t_input.get("client_id", client_id))
                    elif t_name == "evaluate_fincen_exemption":
                        res = evaluate_fincen_exemption(
                            client_id, 
                            t_input.get("employee_count", 0), 
                            t_input.get("gross_revenue", 0.0), 
                            t_input.get("entity_type", "")
                        )
                    else:
                        res = {"error": "Unknown tool"}
                        
                    messages.append({
                        "role": "assistant",
                        "content": [{"type": "tool_use", "id": t_id, "name": t_name, "input": t_input}]
                    })
                    
                    messages.append({
                        "role": "user",
                        "content": [{"type": "tool_result", "tool_use_id": t_id, "content": json.dumps(res)}]
                    })
            continue 
            
        elif response.stop_reason == "end_turn":
            print("  [Agent Action] Synthesis complete.")
            text = response.content[0].text.strip()
            if text.startswith("```json"): text = text[7:-3]
            elif text.startswith("```"): text = text[3:-3]
            try: return json.loads(text)
            except: return {"error": "Failed to parse JSON", "raw": text}

    return {"error": "Exceeded max tool loops"}
