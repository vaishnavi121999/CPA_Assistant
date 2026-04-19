import os
import csv

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "mock_data", "cpa_demo_data")

def extract_unstructured_bank_feed(client_id: str):
    """
    F9 Pipeline: Reads synthetic unmapped messy CSV data.
    """
    csv_path = os.path.join(DATA_DIR, "unstructured_bank_feed.csv")
    transactions = []
    
    if not os.path.exists(csv_path):
        return {"error": "unstructured_bank_feed.csv not found"}
        
    with open(csv_path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row["client_id"] == client_id:
                transactions.append({
                    "tx_id": row["transaction_id"],
                    "date": row["date"],
                    "raw_memo": row["raw_memo"],
                    "amount": float(row["amount"])
                })
                
    return transactions
