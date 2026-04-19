"""
Legislative Enrichment Agent

Takes a raw headline dict (title + teaser from scraper) and produces a structured
rule object via a single LLM call. Already-enriched static rules bypass the LLM.
Runs all enrichments in parallel via ThreadPoolExecutor.
"""
import json
import os
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

import anthropic
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

_HERE = os.path.dirname(os.path.abspath(__file__))
_FDE_ROOT = os.path.dirname(_HERE)
_REPO_ROOT = os.path.dirname(_FDE_ROOT)

load_dotenv(os.path.join(_REPO_ROOT, ".env"))
anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

KNOWN_FORMS = ["1040", "1040 + Sch C", "1065", "1120", "1120-S", "941-X", "5500",
               "1099-DA", "BOI Report", "W-2", "1099-NEC", "1099-MISC"]
KNOWN_INDUSTRIES = [
    "Manufacturing", "Construction", "Real Estate", "Technology / SaaS",
    "Healthcare", "Retail / E-commerce", "Financial Services", "Agriculture",
    "Restaurant / Hospitality", "Logistics & Transportation",
    "Media / Entertainment", "Professional Services", "Non-Profit",
]


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text[text.index("\n") + 1:] if "\n" in text else text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


def _enrich_single(headline: dict) -> dict:
    """
    LLM-enrich one raw headline into a structured rule dict.
    If the headline already has `_pre_enriched`, return that directly.
    """
    # Already structured (from static legislative_updates.json)
    if "_pre_enriched" in headline:
        pre = headline["_pre_enriched"]
        return {
            "update_id": pre.get("update_id", f"LEG-{uuid.uuid4().hex[:6].upper()}"),
            "title": pre.get("title", headline["title"]),
            "summary": pre.get("summary", headline["teaser"]),
            "source": pre.get("source", headline["source"]),
            "date": pre.get("date", headline["date"]),
            "url": headline.get("url", ""),
            "affects_forms": pre.get("affects_forms", []),
            "affects_industries": pre.get("affects_industries", []),
            "affects_states": pre.get("affects_states", []),
            "complexity": pre.get("complexity", "medium"),
            "advisory_hours_estimate": pre.get("advisory_hours_estimate", 2),
            "scope": headline.get("scope", "federal"),
            "state": headline.get("state"),
        }

    model = os.getenv("LEGISLATIVE_RADAR_MODEL", os.getenv("LLM_MODEL", "claude-3-haiku-20240307"))
    prompt = f"""You are a tax intelligence analyst. Given this IRS/state tax news headline and teaser, extract structured data.

HEADLINE: {headline['title']}
TEASER: {headline.get('teaser', '')[:400]}
SOURCE: {headline.get('source', '')}
SCOPE: {headline.get('scope', 'federal')}
STATE: {headline.get('state', 'N/A')}

Known tax forms: {', '.join(KNOWN_FORMS)}
Known industries: {', '.join(KNOWN_INDUSTRIES)}

Return ONLY valid JSON (no markdown):
{{
  "title": "concise title (max 80 chars)",
  "summary": "1-2 sentence plain-english summary of the change and its impact",
  "affects_forms": ["list of affected tax forms from the known forms list above, empty if unclear"],
  "affects_industries": ["list of affected industries from the known list, empty if all industries"],
  "affects_states": ["list of 2-letter state codes if state-specific, empty if federal"],
  "complexity": "low|medium|high",
  "advisory_hours_estimate": 2
}}

Rules for advisory_hours_estimate:
- low complexity (informational, minor change): 1-2 hours
- medium complexity (new election, method change): 2-5 hours  
- high complexity (restructuring, new form, compliance deadline): 5-12 hours"""

    try:
        response = anthropic_client.messages.create(
            model=model,
            max_tokens=512,
            system="Output ONLY valid JSON. No markdown, no prose.",
            messages=[{"role": "user", "content": prompt}],
        )
        text = _strip_fences(response.content[0].text)
        result = json.loads(text)
    except Exception as e:
        logger.warning("[LegislativeEnrichment] LLM failed for '%s': %s", headline["title"][:60], e)
        # Fallback: minimal structure
        result = {
            "title": headline["title"][:80],
            "summary": headline.get("teaser", "")[:200] or "Review recommended.",
            "affects_forms": [],
            "affects_industries": [],
            "affects_states": ([headline["state"]] if headline.get("state") else []),
            "complexity": "medium",
            "advisory_hours_estimate": 2,
        }

    return {
        "update_id": f"LEG-{uuid.uuid4().hex[:6].upper()}",
        "title": result.get("title", headline["title"])[:80],
        "summary": result.get("summary", ""),
        "source": headline.get("source", ""),
        "date": headline.get("date", ""),
        "url": headline.get("url", ""),
        "affects_forms": result.get("affects_forms", []),
        "affects_industries": result.get("affects_industries", []),
        "affects_states": result.get("affects_states", []),
        "complexity": result.get("complexity", "medium"),
        "advisory_hours_estimate": int(result.get("advisory_hours_estimate", 2)),
        "scope": headline.get("scope", "federal"),
        "state": headline.get("state"),
    }


def enrich_rules(headlines: list[dict], max_workers: int = 6) -> list[dict]:
    """
    Enrich a list of raw headlines in parallel. Returns structured rule dicts.
    Pre-enriched static rules bypass the LLM.
    """
    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_enrich_single, h): h for h in headlines}
        for future in as_completed(futures):
            try:
                results.append(future.result())
            except Exception as e:
                logger.warning("[LegislativeEnrichment] Enrichment task failed: %s", e)

    # Sort by date descending
    results.sort(key=lambda r: r.get("date", ""), reverse=True)
    return results
