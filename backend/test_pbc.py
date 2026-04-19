import json
from agents.pbc_agent import execute_smart_pbc_followup

if __name__ == "__main__":
    print("--- Testing F10: Smart PBC Follow-ups ---")
    
    # Client C0072 recently replied that they uploaded 3 specific documents and are working on the rest.
    print("\n[Testing Client C0072: Lakeview Marina Partners - Partial Upload Context]")
    res1 = execute_smart_pbc_followup("C0072")
    if "smart_draft" in res1:
        print(f"\nAI Reasoning: {res1['smart_draft']['ai_reasoning']}")
        print(f"\nSubject: {res1['smart_draft']['email_subject']}")
        print(f"\n{res1['smart_draft']['email_body']}")
    else:
        print(res1)
        
    # Client C0011 replied "Swamped over here. Will try to get these over soon."
    print("\n\n[Testing Client C0011: Santana Family Foundation - Delay Context]")
    res2 = execute_smart_pbc_followup("C0011")
    if "smart_draft" in res2:
        print(f"\nAI Reasoning: {res2['smart_draft']['ai_reasoning']}")
        print(f"\nSubject: {res2['smart_draft']['email_subject']}")
        print(f"\n{res2['smart_draft']['email_body']}")
    else:
        print(res2)
