import json
import os
import anthropic
from pydantic import BaseModel
from typing import List
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))
anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "mock_data", "cpa_demo_data")

class PreBrief(BaseModel):
    executive_summary: str
    unresolved_actions: List[str]
    historical_pain_points: List[str]
    personal_intel: List[str]

def load_data(filename):
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return []

def generate_meeting_brief(client_id: str) -> dict:
    """
    True Agentic execution: Reads raw CRM, transcripts, and emails to synthesize a
    1-page meeting pre-briefing document to ensure CPAs never go into a meeting cold.
    """
    clients = load_data("clients.json")
    meetings = load_data("meeting_transcripts.json")
    emails = load_data("emails.json")

    client_record = next((c for c in clients if c.get("client_id") == client_id), None)
    if not client_record:
        return PreBrief(
            executive_summary="Client not found.",
            unresolved_actions=[],
            historical_pain_points=[],
            personal_intel=[]
        ).model_dump()

    client_meetings = [m for m in meetings if m.get("client_id") == client_id]
    client_emails = [e for e in emails if e.get("client_id") == client_id]

    context_str = f"--- CRM DATA ---\nName: {client_record.get('name')}\nEntity: {client_record.get('entity_type')}\n"
    context_str += f"Services: {client_record.get('services')}\n"
    context_str += f"Annual Fee: ${client_record.get('annual_fee')}\n\n"

    context_str += "--- MEETING TRANSCRIPTS ---\n"
    for m in client_meetings:
        context_str += f"Date: {m.get('meeting_date')}\nTitle: {m.get('meeting_title')}\nTranscript: {m.get('transcript')}\n\n"

    context_str += "--- EMAIL CORRESPONDENCE ---\n"
    for e in client_emails[-15:]: 
        context_str += f"Date: {e.get('date_sent')} | From: {e.get('direction')} | Subject: {e.get('subject')}\nBody: {e.get('body')}\n\n"

    prompt = f"""
    You are the 'Meeting Pre-Briefer Agent' for a top-tier CPA firm. A partner is walking
    into an engagement meeting with this client in 10 minutes and hasn't spoken to them in months.
    
    Extract a concise, scannable intelligence brief based on the provided CRM data, historical transcripts, and recent emails.
    
    Focus on:
    - Unresolved actions (documents they never sent, questions we never explicitly answered).
    - Historical pain points (what went wrong last year? late K-1s? billing disputes?).
    - Personal intel (names of family members, hobbies, or rapport-building facts).
    - Executive summary (2 sentences summarizing the current state of the engagement).

    Context Data:
    {context_str}

    You must return a raw JSON object (and nothing else, no markdown) that perfectly matches this structure:
    {{
        "executive_summary": "string",
        "unresolved_actions": ["string", "string"],
        "historical_pain_points": ["string", "string"],
        "personal_intel": ["string"]
    }}
    """

    try:
        response = anthropic_client.messages.create(
            model=os.getenv("LLM_MODEL", "claude-3-opus-20240229"),
            max_tokens=1000,
            system="You are an elite CPA engagement manager. Output ONLY valid JSON.",
            messages=[
                {"role": "user", "content": prompt}
            ]
        )
        
        content = response.content[0].text.strip()
        if content.startswith("```json"):
            content = content[7:-3]
        elif content.startswith("```"):
            content = content[3:-3]
            
        return json.loads(content)
        
    except Exception as e:
        print("Error in Pre-Briefer Agent:", e)
        return PreBrief(
            executive_summary="Failed to generate brief due to extraction error.",
            unresolved_actions=[],
            historical_pain_points=[],
            personal_intel=[]
        ).model_dump()
