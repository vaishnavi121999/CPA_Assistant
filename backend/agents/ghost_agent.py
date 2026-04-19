import json
import os
import anthropic
from pydantic import BaseModel
from typing import List
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))

anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "mock_data", "cpa_demo_data")

class GhostWiki(BaseModel):
    communication_preferences: str
    recent_firm_changes: List[str]
    red_flags: List[str]
    flight_risk_score_1_to_100: int

def load_data(filename):
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return []

def generate_client_wiki(client_id: str) -> dict:
    """
    True Agentic execution: Reads raw transcripts and emails,
    synthesizes a structured JSON wiki mapping tribal knowledge via Anthropic Claude.
    """
    meetings = load_data("meeting_transcripts.json")
    emails = load_data("emails.json")

    client_meetings = [m for m in meetings if m.get("client_id") == client_id]
    client_emails = [e for e in emails if e.get("client_id") == client_id]

    if not client_meetings and not client_emails:
        return GhostWiki(
            communication_preferences="No data available.",
            recent_firm_changes=[],
            red_flags=[],
            flight_risk_score_1_to_100=0
        ).model_dump()

    context_str = "--- MEETING TRANSCRIPTS ---\n"
    for m in client_meetings:
        context_str += f"Date: {m.get('meeting_date')}\nTranscript: {m.get('transcript')}\n\n"

    context_str += "--- EMAIL CORRESPONDENCE ---\n"
    for e in client_emails[-10:]: # last 10 emails for token efficiency
        context_str += f"From: {e.get('direction')} | Subject: {e.get('subject')}\nBody: {e.get('body')}\n\n"

    prompt = f"""
    You are the 'Ghost Agent' for a top-tier CPA firm. A senior accountant has 
    abruptly left, and a junior accountant needs to take over this client immediately.
    
    You must extract critical "Tribal Knowledge" from the client's historical data.
    Focus exclusively on complex CPA firm interactions:
    - Debt covenants or loan requirements mentioned in meetings.
    - Large asset sales, acquisitions, or GAAP/tax transitions (like ASC 606).
    - Client patience, hostility, or preferred ways of communicating.
    
    Analyze the following data:
    {context_str}
    
    You must return a raw JSON object (and nothing else, no markdown) that perfectly matches this structure:
    {{
        "communication_preferences": "string summary",
        "recent_firm_changes": ["string", "string"],
        "red_flags": ["string", "string"],
        "flight_risk_score_1_to_100": int
    }}
    """

    response = anthropic_client.messages.create(
        model=os.getenv("LLM_MODEL", "claude-3-opus-20240229"),
        max_tokens=1000,
        system="You are a Forensic CPA Knowledge AI. Output ONLY valid JSON.",
        messages=[
            {"role": "user", "content": prompt}
        ]
    )

    try:
        content = response.content[0].text.strip()
        if content.startswith("```json"):
            content = content[7:-3]
        return json.loads(content)
    except Exception as e:
        print("Error parsing Anthropic JSON:", e)
        # Fallback empty state
        return GhostWiki(
            communication_preferences="Failed to parse",
            recent_firm_changes=[],
            red_flags=[],
            flight_risk_score_1_to_100=0
        ).model_dump()
