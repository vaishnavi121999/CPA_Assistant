import json
from pipeline.dispatcher_engine import calculate_dispatch_queue

if __name__ == "__main__":
    print("--- Testing F8: Autonomous Workload Dispatcher ---")
    
    # We will test Staff ID "S018"
    print("\n[Dispatching Next Best Workpaper for S018]")
    result = calculate_dispatch_queue("S018")
    
    if result.get("dispatched_tax_prep_client"):
        winner = result["dispatched_tax_prep_client"]
        print(f"\n=> 🎯 IMMEDIATE DISPATCH (Tax Prep):")
        print(f"Client: {winner['name']} ({winner['client_id']})")
        print(f"Form: {winner['primary_form']} | Deadline: {winner['deadline']} ({winner['days_to_deadline']} days)")
        print(f"Complexity Payload: ${winner['annual_fee_complexity']} | Urgency: {winner['urgency_score']}")
        print(f"Documents Unlocked: {winner['uploaded_docs']}")
    
    if result.get("dispatched_chase_client"):
        chaser = result["dispatched_chase_client"]
        print(f"\n=> 🚨 BLOCKER (Send to Chase Automations):")
        print(f"Client: {chaser['name']} ({chaser['client_id']})")
        print(f"Form: {chaser['primary_form']} | Urgency: {chaser['urgency_score']} | Docs: 0")
        
    print("\n[Full Prep Leaderboard]")
    for idx, c in enumerate(result["full_prep_queue"][:5]):
        print(f"{idx+1}. {c['name']} (Score: {c['urgency_score']})")
