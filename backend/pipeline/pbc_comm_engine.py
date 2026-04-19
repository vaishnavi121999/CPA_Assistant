import os
import json

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "mock_data", "cpa_demo_data")
STORE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "store")


def load_data(filename):
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return []


def _load_dependency_registry() -> list:
    path = os.path.join(STORE_DIR, "dependency_registry.json")
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return []


def extract_pbc_context(client_id: str, tax_year: int = 2025):
    """
    F10 Pipeline: Builds PBC gap from the dependency registry (current tax year deps)
    rather than raw document_receipt_history (which includes all prior years and would
    make every doc appear received regardless of current-year status).
    """
    emails = load_data("emails.json")

    # 1. Isolate the client's email thread
    client_emails = [e for e in emails if e.get("client_id") == client_id]

    if not client_emails:
        return {"error": "No open email threads found for this client."}

    original_request = client_emails[0]
    inbound_thread = [e for e in client_emails if e.get("direction") == "inbound"]

    requested_docs = original_request.get("documents_referenced", [])

    # 2. Read current-year dep status from the dependency registry (the source of truth)
    registry = _load_dependency_registry()
    client_deps = [
        d for d in registry
        if d.get("client_id") == client_id and d.get("tax_year") == tax_year
    ]

    received_doc_types = [d["document_type"] for d in client_deps if d.get("status") == "received"]
    pending_doc_types = [d["document_type"] for d in client_deps if d.get("status") == "pending"]

    # Fall back to requested_docs if registry is empty (not yet bootstrapped)
    if not client_deps and requested_docs:
        pending_doc_types = requested_docs
        received_doc_types = []

    latest_reply = inbound_thread[-1].get("body") if inbound_thread else "No reply received from client."

    return {
        "client_id": client_id,
        "tax_year": tax_year,
        "requested_documents": requested_docs,
        "received_document_types": received_doc_types,
        "pending_document_types": pending_doc_types,
        "latest_client_reply": latest_reply,
        "original_accountant_email": original_request.get("body"),
        "thread_history_count": len(client_emails),
        "registry_bootstrapped": len(client_deps) > 0,
    }
