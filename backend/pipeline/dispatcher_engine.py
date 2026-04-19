import os
import json
from datetime import datetime

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "mock_data", "cpa_demo_data")

def load_data(filename):
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return []

# Mapped 2024 Deadlines
DEADLINES = {
    "1120-S": "2024-03-15",
    "1065": "2024-03-15",
    "1120": "2024-04-15",
    "1040": "2024-04-15",
    "1040 + Sch C": "2024-04-15",
    "1040 + 2555": "2024-04-15",
    "1041": "2024-04-15",
    "990": "2024-05-15"
}

def calculate_dispatch_queue(staff_id: str, today_str: str = "2024-02-01"):
    """
    F8: Autonomous Workload Dispatcher
    Ranks clients mathematically by Urgency = (Annual Fee / Days to Deadline).
    Sorts clients into a "Tax Prep Queue" (Docs received) and a "Chase Queue" (0 Docs).
    """
    clients = load_data("clients.json")
    docs = load_data("document_receipt_history.json")
    
    # 1. Filter clients where the Preparer == staff_id
    staff_clients = [c for c in clients if c.get("preparer") == staff_id]
    if not staff_clients:
        return {"error": f"No clients assigned to preparer {staff_id}."}
        
    today = datetime.strptime(today_str, "%Y-%m-%d")
    
    # 2. Build Doc Count Lookup Map
    doc_counts = {}
    for d in docs:
        cid = d.get("client_id")
        doc_counts[cid] = doc_counts.get(cid, 0) + 1
        
    prep_queue = []
    chase_queue = []
    
    for c in staff_clients:
        cid = c.get("client_id")
        form = c.get("primary_form", "1040")
        deadline_str = DEADLINES.get(form, "2024-04-15")
        deadline = datetime.strptime(deadline_str, "%Y-%m-%d")
        
        days_to_deadline = max((deadline - today).days, 1) # Prevent div/0
        complexity_fee = float(c.get("annual_fee", 1000.0))
        
        # Mathematical Urgency Metric
        urgency_score = complexity_fee / days_to_deadline
        
        uploaded_docs = doc_counts.get(cid, 0)
        
        packet = {
            "client_id": cid,
            "name": c.get("name"),
            "primary_form": form,
            "deadline": deadline_str,
            "days_to_deadline": days_to_deadline,
            "annual_fee_complexity": complexity_fee,
            "uploaded_docs": uploaded_docs,
            "urgency_score": round(urgency_score, 2) # Higher = more urgent
        }
        
        # Structural routing: If zero docs, they cannot be prepped.
        if uploaded_docs > 0:
            prep_queue.append(packet)
        else:
            chase_queue.append(packet)
            
    # Sort queues by urgency score descending
    prep_queue.sort(key=lambda x: x["urgency_score"], reverse=True)
    chase_queue.sort(key=lambda x: x["urgency_score"], reverse=True)
    
    return {
        "staff_id": staff_id,
        "as_of_date": today_str,
        "dispatched_tax_prep_client": prep_queue[0] if prep_queue else None,
        "dispatched_chase_client": chase_queue[0] if chase_queue else None,
        "full_prep_queue": prep_queue,
        "full_chase_queue": chase_queue
    }
