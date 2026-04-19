import json
from main import run_tax_matrix_engine

if __name__ == "__main__":
    print("--- Testing F6 Main Router (Real Data Parsing) ---")
    
    # C0011 has real invoices in invoice_index.json
    print("\n[Executing API Route for C0011]")
    try:
        out = run_tax_matrix_engine("C0011")
        print("\nCalculated Matrix from REAL Data:")
        print(json.dumps(out["mathematical_matrix"], indent=4))
        print("\nLLM Advisory Synthesis:")
        print(out["advisory_presentation"]["executive_summary"])
    except Exception as e:
        print(f"Error: {e}")
