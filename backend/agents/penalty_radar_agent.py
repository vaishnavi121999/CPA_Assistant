import os
import json
import anthropic
from dotenv import load_dotenv

from pipeline.anomaly_engine import calculate_income_anomaly

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))
anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

def execute_penalty_radar(client_id: str, base_year: int = 2023, target_year: int = 2024):
    """
    F7: Estimated Tax Penalty Radar
    Uses mathematical anomaly engine first. If anomaly found, LLM drafts warning.
    """
    # 1. Execute completely deterministic Python logic to read ledger DB
    anomaly_data = calculate_income_anomaly(client_id, base_year, target_year)
    
    # 2. Hard cutoff logic
    if not anomaly_data["is_underpayment_anomaly_detected"]:
        return {
            "client_id": client_id,
            "anomaly_detected": False,
            "metrics": anomaly_data,
            "action": "No Safe Harbor warning needed. Client tracking inline with estimates."
        }
        
    print(f"\n[Penalty Radar] Anomaly DETECTED for {client_id}. Handing matrix to AI Partner...")
    
    # 3. LLM Semantic Presentation Layer
    prompt = f"""
    You are an aggressive, protective CPA.
    My deterministic Python engine scanned the actual W2/K-1 tax ledgers and found a massive income spike for Client: {client_id}.
    
    Mathematical Delta matrix:
    - Base Year ({base_year}) Total Income: ${anomaly_data['base_income']:,.2f}
    - Target Year ({target_year}) Total Income: ${anomaly_data['target_income']:,.2f}
    - Income Growth: +${anomaly_data['delta']:,.2f} (+{anomaly_data['growth_pct']}%)
    
    If they just paid their standard 110% safe harbor based on {base_year}, they are going to be shockingly under-withheld for {target_year}. They need to make an emergency Q4 estimated tax payment, or they will face heavy IRS underpayment penalties at year-end extension time.
    
    Draft an urgent, professional email to the client predicting this risk. Give them the exact mathematical delta so they know we are actively monitoring their financials.
    
    Respond STRICTLY in valid JSON format:
    {{
        "executive_summary": "Internal partner explanation of the risk.",
        "client_email_draft": "Subject: ... Body: ..."
    }}
    """
    
    model = os.getenv("LLM_MODEL", "claude-3-opus-20240229")
    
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
        advisory = json.loads(content)
        return {
            "client_id": client_id,
            "anomaly_detected": True,
            "metrics": anomaly_data,
            "advisory": advisory
        }
    except Exception as e:
        return {
            "client_id": client_id,
            "anomaly_detected": True,
            "metrics": anomaly_data,
            "error": f"Failed to parse LLM advisory JSON. Raw: {content}"
        }
