import os
import json
import anthropic
from dotenv import load_dotenv

from pipeline.pbc_comm_engine import extract_pbc_context

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))
anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

def execute_smart_pbc_followup(client_id: str):
    """
    F10: Smart PBC Follow-up Agent
    Uses LLM to cross-reference portal uploads with actual open email thread negotiations.
    """
    context = extract_pbc_context(client_id)
    
    if "error" in context:
        return context
        
    prompt = f"""
    You are an expert CPA communicating with a client regarding missing tax documents.
    Accountants usually send dumb automated reminders ("Upload your forms"). You are going to send a smart, hyper-contextual reminder.
    
    Here is the exact data matrix for Client {client_id}:
    
    1. ORIGINAL DOCUMENTS REQUESTED:
    {json.dumps(context["requested_documents"], indent=2)}
    
    2. DOCUMENTS ALREADY RECEIVED (current tax year {context.get("tax_year", 2025)}):
    {json.dumps(context["received_document_types"], indent=2)}

    3. DOCUMENTS STILL PENDING:
    {json.dumps(context["pending_document_types"], indent=2)}
    
    4. THE CLIENT'S MOST RECENT EMAIL REPLY:
    "{context["latest_client_reply"]}"
    
    YOUR GOAL:
    Draft a polite, professional, and concise follow-up email.
    - FIRST, explicitly acknowledge their last reply (e.g. if they said they are swamped, say you understand they are busy. If they uploaded some docs, thank them for the specific docs they uploaded).
    - SECOND, list exactly what is still pending. Do not ask for documents already marked as received.
    - Keep it very brief and conversational.
    
    Output STRICTLY valid JSON ONLY:
    {{
        "email_subject": "...",
        "email_body": "...",
        "ai_reasoning": "Quick 1 sentence explaining why you drafted it this way."
    }}
    """
    
    model = os.getenv("LLM_MODEL", "claude-3-opus-20240229")
    
    print(f"\n[PBC Agent] Analyzing thread context and portal history for {client_id}...")
    
    res = anthropic_client.messages.create(
        model=model,
        max_tokens=800,
        system="Output strictly valid JSON and nothing else. No markdown wrapping.",
        messages=[{"role": "user", "content": prompt}]
    )
    
    content = res.content[0].text.strip()
    if content.startswith("```json"):
        content = content[7:-3]
    elif content.startswith("```"):
        content = content[3:-3]
        
    try:
        draft = json.loads(content)
        return {
            "client_id": client_id,
            "context_analyzed": context,
            "smart_draft": draft
        }
    except Exception as e:
        return {"error": f"Failed to parse LLM draft JSON. Raw: {content}"}
