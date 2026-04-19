import os
import json
import anthropic
from dotenv import load_dotenv

from pipeline.metrics_engine import execute_get_client_metrics, execute_scan_communication_sentiment

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"))
anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

# Define the tools available to the Agent
TOOLS = [
    {
        "name": "get_client_metrics",
        "description": "Calculates exact mathematical KPIs regarding operational friction: staff hours wasted chasing documents, document upload counts, and ignored email reminders.",
        "input_schema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string", "description": "The client identifier."}
            },
            "required": ["client_id"]
        }
    },
    {
        "name": "scan_communication_sentiment",
        "description": "Pulls raw bodies and subjects of recent inbound emails for semantic analysis.",
        "input_schema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string", "description": "The client identifier."}
            },
            "required": ["client_id"]
        }
    }
]

def analyze_flight_risk(client_id: str):
    """
    A true Orchestrator loop. The AI is given a goal and repeatedly
    decides which tools to call until it can fulfill the prompt.
    """
    print(f"\n[Agent Orchestrator] Initializing Flight Risk analysis for {client_id}...")
    
    messages = [
        {
            "role": "user",
            "content": f"""
            Analyze the flight risk (churn probability 1-100) for client {client_id}. 
            You MUST use the 'get_client_metrics' and 'scan_communication_sentiment' tools
            to gather evidence before answering. Do not guess.
            
            When providing your final answer, output ONLY valid JSON in this format:
            {{
               "flight_risk_score": 85,
               "evidence": ["Math metric 1", "Sentiment observation 1"],
               "action_recommendation": "Fire the client / Have partner call them"
            }}
            """
        }
    ]

    model = os.getenv("LLM_MODEL", "claude-3-opus-20240229")
    max_loops = 5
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
            # The AI decided it needs to run a python function
            for content_block in response.content:
                if content_block.type == "tool_use":
                    tool_name = content_block.name
                    tool_input = content_block.input
                    tool_use_id = content_block.id
                    
                    print(f"  [Agent Action] Decided to call tool: {tool_name}")
                    
                    # Execute deterministic Python logic based on AI decision
                    if tool_name == "get_client_metrics":
                        result = execute_get_client_metrics(tool_input["client_id"])
                    elif tool_name == "scan_communication_sentiment":
                        result = execute_scan_communication_sentiment(tool_input["client_id"])
                    else:
                        result = {"error": "Unknown tool"}
                        
                    # Add AI's tool call AND the python result back to the conversation thread
                    messages.append({
                        "role": "assistant",
                        "content": [
                            {"type": "tool_use", "id": tool_use_id, "name": tool_name, "input": tool_input}
                        ]
                    })
                    
                    messages.append({
                        "role": "user",
                        "content": [
                            {"type": "tool_result", "tool_use_id": tool_use_id, "content": json.dumps(result)}
                        ]
                    })
            continue # Continue loop to let AI process the python tool result
            
        elif response.stop_reason == "end_turn":
            # The AI has all the info it needs and has provided the final JSON
            print("  [Agent Action] Synthesis complete. Formatting JSON output.")
            content = response.content[0].text.strip()
            if content.startswith("```json"):
                content = content[7:-3]
            elif content.startswith("```"):
                content = content[3:-3]
            
            try:
                return json.loads(content)
            except Exception as e:
                return {"error": "Failed to parse final AI output", "raw": content}

    return {"error": "Agent looping exceeded max bound without resolution"}
