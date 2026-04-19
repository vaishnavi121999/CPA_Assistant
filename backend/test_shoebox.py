import json
from agents.shoebox_agent import execute_shoebox_sorter

if __name__ == "__main__":
    print("--- Testing F9: The Shoebox Sorter ---")
    
    # We synthetic generated data for C0002
    print("\n[Executing AI Sorter for Client C0002 Unstructured Feeds]")
    
    result = execute_shoebox_sorter("C0002")
    
    if "error" in result:
        print(result)
    else:
        print("\n=> RECONCILED LEDGER:")
        for t in result["reconciled_ledger"]:
            print(f"- {t['date']} | {t['raw_memo'].ljust(25)} | ${str(t['amount']).ljust(8)} => [{t['irs_category']}]")
            print(f"       (AI Note: {t['ai_reasoning']})")
        
        print("\nReady to export to QuickBooks API.")
