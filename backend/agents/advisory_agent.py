import os
import json
import anthropic
from pydantic import BaseModel
from dotenv import load_dotenv

from pipeline.advisory_filter import get_recent_transcripts

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))
anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

model = os.getenv("LLM_MODEL", "claude-3-opus-20240229")

# --- Define JSON enforcement schemas via Pydantic ---
class Hypothesis(BaseModel):
    extracted_upsell_type: str
    rationale: str
    estimated_firm_value: int

class CriticReview(BaseModel):
    is_false_positive: bool
    confidence_score_0_to_100: int
    critic_reasoning: str
    final_classification: str # "DISCARD", "NURTURE_TRACK", "HOT_LEAD"


def run_analyst_agent(transcript_text: str) -> dict:
    """Agent Node A: The Junior Analyst extracting hypotheses."""
    prompt = f"""
    You are a Junior Financial Analyst. Read this transcript and identify ANY potential
    advisory opportunity (e.g. 1031 Exchange, Estate Planning, R&D credits, Succession Planning).
    Be aggressive and extract any possible match, even if vague.
    
    Transcript: {transcript_text}
    
    Return ONLY JSON matching:
    {{
       "extracted_upsell_type": "The service",
       "rationale": "Why you picked it",
       "estimated_firm_value": 5000
    }}
    """
    res = anthropic_client.messages.create(
        model=model,
        max_tokens=500,
        system="Output strictly valid JSON and nothing else.",
        messages=[{"role": "user", "content": prompt}]
    )
    text = res.content[0].text.strip()
    if text.startswith("```json"): text = text[7:-3]
    elif text.startswith("```"): text = text[3:-3]
    return json.loads(text)


def run_partner_critic_agent(transcript_text: str, hypothesis: dict) -> dict:
    """Agent Node B: The Senior Partner ruthlessly killing false positives."""
    prompt = f"""
    You are an elite, highly skeptical CPA Senior Partner. 
    A Junior Analyst submitted this advisory hypothesis to pitch a client.
    
    Hypothesis:
    {json.dumps(hypothesis)}
    
    Raw Context:
    {transcript_text}
    
    YOUR JOB IS TO DESTROY FALSE POSITIVES. 
    If the client is selling a "car" or "laptop", kill the 1031 Exchange pitch.
    If the client says "maybe someday", kill the HOT_LEAD and make it NURTURE_TRACK.
    Only pass actual, concrete tax/accounting events as HOT_LEAD.

    Return ONLY JSON matching:
    {{
        "is_false_positive": true/false,
        "confidence_score_0_to_100": int,
        "critic_reasoning": "string",
        "final_classification": "DISCARD | NURTURE_TRACK | HOT_LEAD"
    }}
    """
    res = anthropic_client.messages.create(
        model=model,
        max_tokens=600,
        system="Output strictly valid JSON and nothing else.",
        messages=[{"role": "user", "content": prompt}]
    )
    text = res.content[0].text.strip()
    if text.startswith("```json"): text = text[7:-3]
    elif text.startswith("```"): text = text[3:-3]
    return json.loads(text)


def extract_advisory_insights() -> list:
    """Orchestrates the Actor-Critic pipeline across the recent firm data."""
    meetings = get_recent_transcripts()
    verified_insights = []
    
    print(f"\n[Multi-Agent Pipeline] Loaded {len(meetings)} filtered transcripts for analysis.")
    
    for meet in meetings[:3]: # Cap at 3 for demo API costs
        client_id = meet.get("client_id")
        text = meet.get("transcript")
        
        # 1. Analyst Hypothesizes
        print(f"  [Node A Analyst] Analyzing transcript for {client_id}...")
        try:
            hypothesis = run_analyst_agent(text)
        except Exception as e:
            continue
            
        # 2. Partner Criticises
        print(f"  [Node B Critic] Auditing analyst hypothesis...")
        try:
            critique = run_partner_critic_agent(text, hypothesis)
        except Exception as e:
             continue
             
        # 3. Fusion
        if critique.get("final_classification") in ["HOT_LEAD", "NURTURE_TRACK"]:
            verified_insights.append({
                "client_id": client_id,
                "client_name": meet.get("client_name"),
                "upsell_type": hypothesis.get("extracted_upsell_type"),
                "value": hypothesis.get("estimated_firm_value"),
                "classification": critique.get("final_classification"),
                "partner_rationale": critique.get("critic_reasoning")
            })
            
    return verified_insights
