import os
import json
import anthropic
from dotenv import load_dotenv

from pipeline.shoebox_pipeline import extract_unstructured_bank_feed

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))
anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

def execute_shoebox_sorter(client_id: str):
    """
    F9: The Shoebox Sorter
    Takes highly unstructured CSV string payloads and uses LLM to map them to IRS categories.
    """
    transactions = extract_unstructured_bank_feed(client_id)
    
    if isinstance(transactions, dict) and "error" in transactions:
        return transactions
        
    if not transactions:
        return {"error": "No unstructured transactions found for this client."}
        
    # Build prompt payload (send only the raw memos and IDs to save tokens)
    payload = [{"tx_id": t["tx_id"], "raw_memo": t["raw_memo"]} for t in transactions]
    
    prompt = f"""
    You are an expert CPA Bookkeeper. I am giving you a "shoebox" of raw, messy bank feed memos.
    Classify each transaction strictly into one of the following standard IRS Chart of Accounts categories:
    - Software/IT
    - Meals & Entertainment
    - Travel
    - Payroll
    - Gas/Auto
    - Office Supplies
    - Uncategorized (Only if you truly have no idea)
    
    Data to classify:
    {json.dumps(payload, indent=2)}
    
    Respond STRICTLY in valid JSON matching this exact structure:
    {{
        "classifications": [
            {{
                "tx_id": "...",
                "raw_memo": "...",
                "irs_category": "...",
                "confidence_reasoning": "Quick 1 sentence why."
            }}
        ]
    }}
    """
    
    model = os.getenv("LLM_MODEL", "claude-3-opus-20240229")
    
    print(f"\n[Shoebox Sorter] Translating {len(payload)} raw bank feeds for {client_id}...")
    
    res = anthropic_client.messages.create(
        model=model,
        max_tokens=1500,
        system="Output strictly valid JSON and nothing else. No markdown wrapping.",
        messages=[{"role": "user", "content": prompt}]
    )
    
    content = res.content[0].text.strip()
    if content.startswith("```json"):
        content = content[7:-3]
    elif content.startswith("```"):
        content = content[3:-3]
        
    try:
        classifications = json.loads(content)
        
        # Merge the classifications back with the full Transaction objects (Amount, Date)
        final_ledger = []
        class_map = {c["tx_id"]: c for c in classifications.get("classifications", [])}
        
        for t in transactions:
            mapped = class_map.get(t["tx_id"], {})
            final_ledger.append({
                "tx_id": t["tx_id"],
                "date": t["date"],
                "raw_memo": t["raw_memo"],
                "amount": t["amount"],
                "irs_category": mapped.get("irs_category", "Uncategorized"),
                "ai_reasoning": mapped.get("confidence_reasoning", "Parse error")
            })
            
        return {"client_id": client_id, "reconciled_ledger": final_ledger}
        
    except Exception as e:
        return {"error": f"Failed to parse LLM array JSON. Raw: {content}"}
