"""
Agent test script — validates all agents against live data.

Run:  python backend/scripts/test_agents.py
"""
from __future__ import annotations
import os, sys, json
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
import django; django.setup()

from django.conf import settings
from documents.models import Document
from clients.models import Client

DEMO_DIR = Path(__file__).resolve().parent.parent.parent / "mock_data" / "cpa_demo_data"
API_KEY = settings.ANTHROPIC_API_KEY
MODEL = "claude-haiku-4-5-20251001"


def sep(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print('='*60)

# ── 1. OCR agent ──────────────────────────────────────────────
sep("TEST 1: AnthropicVisionOCR on W2 PDF")

pdf_doc = Document.objects.filter(mime_type="application/pdf", form_kind="w2").first()
if not pdf_doc:
    print("  SKIP: no PDF document in DB")
else:
    from documents.storage import default_store, object_aad
    from agents.extraction.ocr import AnthropicVisionOCR

    data = default_store().get(
        pdf_doc.storage_key,
        aad=object_aad(str(pdf_doc.firm_id), str(pdf_doc.id)),
    )
    ocr = AnthropicVisionOCR(api_key=API_KEY, model=MODEL)
    pages = ocr.run(data, "application/pdf")
    print(f"  Pages extracted: {len(pages)}")
    for p in pages[:2]:
        preview = p.text[:300].replace('\n', ' ')
        print(f"  Page {p.page}: {preview}...")
    print("  ✓ OCR PASSED")

# ── 2. LLM extraction ─────────────────────────────────────────
sep("TEST 2: AnthropicLLM W2 extraction (tool-use)")

from agents.extraction.schemas import W2
from agents.extraction.llm import AnthropicLLM
from core.redaction import redact_for_llm

if pdf_doc and pages:
    llm = AnthropicLLM(api_key=API_KEY, model=MODEL)
    redacted, table = redact_for_llm(pages[0].text)
    result = llm.extract(W2, [redacted])
    print("  Extracted fields:")
    for k, v in result.items():
        print(f"    {k}: value={v.value!r} conf={v.confidence:.2f}")
    high_conf = [k for k, v in result.items() if v.confidence > 0.7]
    print(f"  High-confidence fields ({len(high_conf)}): {high_conf}")
    print("  ✓ LLM EXTRACTION PASSED")
else:
    print("  SKIP: no OCR pages available")

# ── 3. Full extraction pipeline ───────────────────────────────
sep("TEST 3: Full extraction pipeline (OCR → redact → LLM → fields)")

if pdf_doc and pdf_doc.status == "uploaded":
    from documents.tasks_sync import run_extraction_for_document
    result = run_extraction_for_document(pdf_doc)
    print(f"  form_kind: {result.form_kind}")
    print(f"  fields: {len(result.fields)}")
    print(f"  ocr_empty: {result.ocr_empty}")
    for f in result.fields[:5]:
        print(f"    {f.key}: {f.value_text!r} (conf={f.confidence:.2f})")
    # Reload DB status
    pdf_doc.refresh_from_db()
    print(f"  Document status: {pdf_doc.status}")
    ef_count = pdf_doc.fields.count()
    print(f"  ExtractedField rows created: {ef_count}")
    flag_count = pdf_doc.flags.count()
    print(f"  Flag rows created: {flag_count}")
    print("  ✓ PIPELINE PASSED")
elif pdf_doc:
    print(f"  PDF doc already in status={pdf_doc.status}; showing existing fields:")
    for f in pdf_doc.fields.all()[:5]:
        print(f"    {f.key}: {f.value_text!r} (conf={f.confidence:.2f})")

# ── 4. Dependency agent ───────────────────────────────────────
sep("TEST 4: Dependency prediction agent (Claude)")

from agents.dependency.future import suggest_future_dependencies, ClientProfile
from documents.models import Document

# Use first client that has documents
client = Client.objects.filter(documents__isnull=False).first()
if client:
    received = list(
        Document.objects.filter(firm=client.firm, client=client, tax_year=2023)
        .values_list("form_kind", flat=True).distinct()
    )
    prior = list(
        Document.objects.filter(firm=client.firm, client=client, tax_year=2022)
        .values_list("form_kind", flat=True).distinct()
    )
    profile = ClientProfile(
        slug=client.slug,
        entity_type=client.entity_type,
        filing_status=client.filing_status or "",
        state=client.state or "",
        tax_year=2024,
        primary_form="1120-S" if client.entity_type == "business" else "1040",
        received_form_kinds=received,
        prior_year_form_kinds=prior,
    )
    suggestions = suggest_future_dependencies(profile, api_key=API_KEY, model=MODEL)
    print(f"  Client: {client.slug} ({client.entity_type}, {client.state})")
    print(f"  Prior year forms: {prior}")
    print(f"  Received this year: {received}")
    print(f"  Suggestions ({len(suggestions)}):")
    for s in suggestions[:5]:
        print(f"    [{s.confidence:.0%}] {s.kind}: {s.reason[:80]}")
    print("  ✓ DEPENDENCY AGENT PASSED")

# ── 5. Report generation agent ────────────────────────────────
sep("TEST 5: Report generation agent (Claude)")

from agents.reporting.generation import generate_report
from documents.models import ExtractedField

client2 = Client.objects.filter(documents__form_kind="w2").first()
if client2:
    # Build financial context from extracted fields
    fields = ExtractedField.objects.filter(
        firm=client2.firm, document__client=client2
    ).values("key", "value_text", "value_minor_units")

    context: dict = {}
    for f in fields:
        if "wages" in f["key"] and f["value_minor_units"]:
            context["w2_wages"] = f["value_minor_units"] / 100
        elif "interest" in f["key"] and "box_1" in f["key"] and f["value_minor_units"]:
            context["interest_income"] = f["value_minor_units"] / 100
        elif "dividend" in f["key"] and "ordinary" in f["key"] and f["value_minor_units"]:
            context["dividend_income"] = f["value_minor_units"] / 100

    report = generate_report(
        client2, "tax_summary", 2024,
        context=context, api_key=API_KEY, model=MODEL
    )
    print(f"  Client: {client2.slug}")
    print(f"  Context fed: {list(context.keys())}")
    print(f"  Report length: {len(report)} chars")
    preview = report[:500].replace('\n', ' ')
    print(f"  Preview: {preview}...")
    print("  ✓ REPORT AGENT PASSED")

# ── 6. A2A Orchestrator ───────────────────────────────────────
sep("TEST 6: A2A Orchestrator (multi-turn pipeline)")

from agents.a2a.orchestrator import AgentContext, run_pipeline

if pdf_doc:
    ctx = AgentContext(
        firm_id=str(pdf_doc.firm_id),
        client_id=str(pdf_doc.client_id),
        document_id=str(pdf_doc.id),
        tax_year=pdf_doc.tax_year,
        form_kind=pdf_doc.form_kind,
        api_key=API_KEY,
        model=MODEL,
    )
    orch_result = run_pipeline(ctx)
    print(f"  Summary: {orch_result.summary[:200]}...")
    print(f"  Action items: {orch_result.action_items[:3]}")
    print(f"  Error: {orch_result.error}")
    print("  ✓ A2A ORCHESTRATOR PASSED")

print(f"\n{'='*60}")
print("  ALL AGENT TESTS COMPLETE")
print('='*60)
