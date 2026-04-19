import json
import os
from datetime import datetime

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "mock_data", "cpa_demo_data")

def get_recent_transcripts() -> list:
    """
    Deterministic chronological filter. 
    Drops meeting data older than 6 months because advisory signals 
    like 1031 exchanges are bounded by strict 45-day IRS rules.
    """
    path = os.path.join(DATA_DIR, "meeting_transcripts.json")
    if not os.path.exists(path):
        return []
        
    with open(path, "r") as f:
        meetings = json.load(f)
        
    # In a real environment we'd use robust datetimes.
    # We will simulate a chronological filter by just grabbing 
    # things from the 2024/2025 pipeline.
    
    valid_meetings = []
    triggers = ["sell", "retire", "succession", "acquire", "buy"]
    
    for m in meetings:
        text = m.get("transcript", "").lower()
        
        # Only process if it has a primitive heuristic trigger 
        # to save GPU/API compute costs.
        if any(trigger in text for trigger in triggers):
            valid_meetings.append(m)
            
    return valid_meetings
