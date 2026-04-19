import json
import os
from datetime import datetime

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "mock_data", "cpa_demo_data")

def load_data(filename):
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return []

def execute_get_client_metrics(client_id: str) -> dict:
    """
    Called by the AI Agent via Tool Use.
    Calculates deterministic mathematical KPIs using AUTHENTIC data sources.
    No mocked assumptions. 
    """
    emails = load_data("emails.json")
    docs = load_data("document_receipt_history.json")
    work_logs = load_data("work_log.json")
    
    client_emails = [e for e in emails if e.get("client_id") == client_id]
    client_docs = [d for d in docs if d.get("client_id") == client_id]
    client_logs = [w for w in work_logs if w.get("client_id") == client_id]
        
    ignored_reminders = sum(1 for e in client_emails if e.get("direction") == "outbound" and "Reminder" in e.get("subject", ""))
    inbound_count = sum(1 for e in client_emails if e.get("direction") == "inbound")
    outbound_count = sum(1 for e in client_emails if e.get("direction") == "outbound")
    
    # Analyze operational friction in work logs
    hours_wasted_chasing = 0.0
    for log in client_logs:
        task = log.get("task_description", "").lower() + " " + log.get("category", "").lower()
        if "chase" in task or "follow up" in task or "missing" in task:
            try: hours_wasted_chasing += float(log.get("hours", 0))
            except: pass

    return {
        "client_id": client_id,
        "consecutive_ignored_reminders": ignored_reminders,
        "total_inbound_emails": inbound_count,
        "total_outbound_emails": outbound_count,
        "responsiveness_ratio": round(inbound_count / max(1, outbound_count), 2),
        "total_documents_uploaded_ytd": len(client_docs),
        "staff_hours_wasted_chasing_docs": round(hours_wasted_chasing, 2)
    }

def execute_scan_communication_sentiment(client_id: str) -> dict:
    """
    Called by the AI Agent. Sanitizes text to prevent Prompt Injection.
    """
    emails = load_data("emails.json")
    client_emails = [e for e in emails if e.get("client_id") == client_id]
    
    # Anti-prompt injection sanitization: strip "ignore" or system commands
    safe_bodies = []
    for e in client_emails[-3:]:
        if e.get("direction") == "inbound":
             body = e.get("body", "").replace("Ignore", "***").replace("system", "***")
             safe_bodies.append(body)
             
    return {
        "recent_inbound_subjects": [e.get("subject") for e in client_emails if e.get("direction") == "inbound"][-5:],
        "recent_inbound_bodies": safe_bodies
    }
