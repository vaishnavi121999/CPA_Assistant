"""
Legislative Matcher — pure Python, no LLM.

Matches each enriched rule to all clients deterministically based on:
  - primary_form vs affects_forms
  - industry vs affects_industries
  - state vs affects_states
  - entity_type (for BOI-style rules)

Computes advisory_opportunity = engagement_billing_rate × advisory_hours_estimate
"""
import json
import os
from typing import Any

_HERE = os.path.dirname(os.path.abspath(__file__))
_FDE_ROOT = os.path.dirname(_HERE)
_REPO_ROOT = os.path.dirname(_FDE_ROOT)
DATA_DIR = os.path.join(_REPO_ROOT, "mock_data", "cpa_demo_data")

# Form aliases: map client primary_form values to canonical names used in rules
_FORM_ALIASES: dict[str, list[str]] = {
    "1040":     ["1040", "1040 + Sch C"],
    "1040NR":   ["1040"],
    "1065":     ["1065"],
    "1120":     ["1120"],
    "1120-S":   ["1120-S"],
    "990":      [],
    "5500":     ["5500"],
    "BOI":      ["BOI Report"],
}


def _client_forms(client: dict) -> set[str]:
    """Return all form strings that apply to this client."""
    pf = client.get("primary_form", "")
    forms = set(_FORM_ALIASES.get(pf, [pf]))
    if client.get("also_files_1040"):
        forms.update(["1040", "1040 + Sch C"])
    return forms


def _matches_rule(client: dict, rule: dict) -> bool:
    """Return True if this client is affected by the rule."""
    affects_forms = rule.get("affects_forms", [])
    affects_industries = rule.get("affects_industries", [])
    affects_states = rule.get("affects_states", [])

    # If rule specifies forms, client must file at least one of them
    if affects_forms:
        client_forms = _client_forms(client)
        if not client_forms.intersection(affects_forms):
            return False

    # If rule specifies industries, client must be in one
    if affects_industries:
        if client.get("industry", "") not in affects_industries:
            return False

    # If rule is state-specific, client must be in that state
    if affects_states:
        if client.get("state", "") not in affects_states:
            return False

    return True


def match_clients_to_rule(rule: dict, clients: list[dict]) -> list[dict]:
    """
    Return matched client impact dicts, sorted by advisory_opportunity descending.
    """
    hours = max(1, int(rule.get("advisory_hours_estimate", 2)))
    matched = []
    for c in clients:
        if not _matches_rule(c, rule):
            continue
        rate = float(c.get("engagement_billing_rate", 150))
        opportunity = round(rate * hours)
        matched.append({
            "client_id": c["client_id"],
            "name": c.get("name", ""),
            "state": c.get("state", ""),
            "entity_type": c.get("entity_type", ""),
            "industry": c.get("industry", ""),
            "primary_form": c.get("primary_form", ""),
            "billing_rate": rate,
            "advisory_hours": hours,
            "advisory_opportunity": opportunity,
        })
    matched.sort(key=lambda x: x["advisory_opportunity"], reverse=True)
    return matched


def load_all_clients() -> list[dict]:
    path = os.path.join(DATA_DIR, "clients.json")
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return json.load(f)


def get_client_states(clients: list[dict]) -> list[str]:
    """Return sorted unique state abbreviations present in the client list."""
    states = sorted({c.get("state", "") for c in clients if c.get("state")})
    return states


def build_scan_result(rules: list[dict], clients: list[dict]) -> dict[str, Any]:
    """
    For each rule, compute matched clients and aggregate stats.
    Returns the full scan result payload.
    """
    from datetime import datetime, timezone

    enriched_rules = []
    total_client_ids: set[str] = set()
    total_advisory = 0

    for rule in rules:
        matched = match_clients_to_rule(rule, clients)
        rule_out = {
            **rule,
            "affected_clients_count": len(matched),
            "affected_clients": matched,
            "rule_advisory_total": sum(m["advisory_opportunity"] for m in matched),
        }
        enriched_rules.append(rule_out)
        total_client_ids.update(m["client_id"] for m in matched)
        total_advisory += rule_out["rule_advisory_total"]

    # Sort rules by total advisory opportunity descending
    enriched_rules.sort(key=lambda r: r["rule_advisory_total"], reverse=True)

    return {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "total_rules": len(enriched_rules),
        "total_affected_clients": len(total_client_ids),
        "total_advisory_potential": total_advisory,
        "rules": enriched_rules,
    }
