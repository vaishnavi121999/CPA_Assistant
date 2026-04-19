import os
import json
import anthropic
from dotenv import load_dotenv

from pipeline.tax_calculator import generate_tax_simulations

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))
anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

model = os.getenv("LLM_MODEL", "claude-3-opus-20240229")

def generate_advisory_proposal(client_id: str, ytd_profit: float, cash_reserves: float) -> dict:
    """
    Combines strict math simulation with LLM translation.
    """
    
    # 1. Mathematical Simulation (No LLM hallucinations allowed)
    matrix = generate_tax_simulations(ytd_profit, cash_reserves)
    
    # 2. Semantic Translation (The LLM as Senior Partner)
    prompt = f"""
    You are the Senior Tax Partner at a top-tier firm.
    I am handing you the raw mathematical tax simulation matrix for Client {client_id}.
    
    MATRIX DATA:
    {json.dumps(matrix, indent=2)}
    
    YOUR DIRECTIVES:
    1. Do not recalculate the math. Trust the matrix.
    2. Write a highly technical but readable "Executive Proposal" that explains the ROI of the winning scenario.
    3. If the NOL trap is active, pivot your tone heavily to "Loss Harvesting / R&D Offsets".
    4. Provide the exact wording the CPA should paste into the email to pitch this.
    
    Output strictly valid JSON:
    {{
        "executive_summary": "string",
        "winning_scenario": "Name of best scenario",
        "email_pitch": "string"
    }}
    """
    
    res = anthropic_client.messages.create(
        model=model,
        max_tokens=1500,
        system="Output strictly valid JSON and nothing else.",
        messages=[{"role": "user", "content": prompt}]
    )
    
    text = res.content[0].text.strip()
    if text.startswith("```json"): text = text[7:-3]
    elif text.startswith("```"): text = text[3:-3]
    
    try:
        translation = json.loads(text)
    except Exception as e:
        return {"error": f"Failed to translate matrix: {str(e)}", "raw": text}
        
    # Return both the raw math (for UI charts) and the AI semantic layer 
    return {
        "mathematical_matrix": matrix,
        "advisory_presentation": translation
    }
