"""
Bulk bootstrap all 150 clients for TY2025.

Reads clients.json, calls bootstrap_client_dependencies for each client,
and saves results to store/bootstrap_log.json.

Run from backend/:
    python -m scripts.bulk_bootstrap
"""
import sys
import os
import json
from datetime import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
_BACKEND = os.path.dirname(_HERE)
sys.path.insert(0, _BACKEND)

from pipeline.dependency_engine import bootstrap_client_dependencies, _load_data

TAX_YEAR = 2025
LOG_PATH = os.path.join(_BACKEND, "store", "bootstrap_log.json")


def main():
    clients = _load_data("clients.json")
    print(f"Bootstrapping {len(clients)} clients for TY{TAX_YEAR}...")

    results = []
    total_created = 0
    total_received = 0
    total_pending = 0
    errors = []

    for i, c in enumerate(clients):
        cid = c["client_id"]
        try:
            r = bootstrap_client_dependencies(cid, TAX_YEAR)
            results.append(r)
            total_created += r.get("created", 0)
            total_received += r.get("received_on_bootstrap", 0)
            total_pending += r.get("pending_new", 0)
            if (i + 1) % 25 == 0:
                print(f"  {i + 1}/{len(clients)} done...")
        except Exception as e:
            errors.append({"client_id": cid, "error": str(e)})
            print(f"  ERROR {cid}: {e}")

    summary = {
        "ran_at": datetime.utcnow().isoformat(),
        "tax_year": TAX_YEAR,
        "clients_processed": len(clients),
        "total_deps_created": total_created,
        "total_received_on_bootstrap": total_received,
        "total_pending_new": total_pending,
        "errors": errors,
    }

    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, "w") as f:
        json.dump({"summary": summary, "per_client": results}, f, indent=2)

    print(f"\nDone.")
    print(f"  Deps created : {total_created}")
    print(f"  Pre-received : {total_received}")
    print(f"  Pending new  : {total_pending}")
    print(f"  Errors       : {len(errors)}")
    print(f"  Log saved    : {LOG_PATH}")


if __name__ == "__main__":
    main()
