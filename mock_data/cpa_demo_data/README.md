# CPA Firm Demo Data — PAST-ONLY RAW OBSERVATIONS

Generated: March 15, 2026
Firm: Henderson & Associates
Scenario: Mid-size firm, peak busy season (TY 2025 in progress,
TY 2024 and earlier on file). Staff drowning in document
chasing and manual reporting — your AI tool will optimize this.

## Design principle

Every record ALREADY HAPPENED. No expectations, no plans, no predictions.
Your agents consume this and produce the optimizations on top.

## Files

| File | Records | What it is |
|------|---------|---|
| clients.json | 150 | Static CRM records |
| staff.json | 25 | Firm roster |
| document_receipt_history.json | 3117 | Documents clients HAVE sent across years (431 linked to tax form JSONs) |
| work_log.json | 7468 | Hours actually burned — includes 554 hrs on doc chasing |
| emails.json | 956 | Past correspondence — each references specific documents from receipt history |
| meeting_transcripts.json | 30 | Past meetings — topics match client entity type & filed tax forms |
| legislative_updates.json | 8 | External facts (IRS, Treasury, state agencies) |
| invoice_index.json | 25 | Sample vendor invoice PDFs |
| bank_statement_index.json | 15 | Sample bank statement PDFs |
| tax_forms_index.json | — | Master index of synthetic tax form JSONs |
| tax_forms/w2/*.json | 120 | Past W-2s (HNW, expat, S-Corp owners, C-Corp execs) |
| tax_forms/1099_nec/*.json | 82 | 1099-NECs (bundled per client/year) |
| tax_forms/1099_int/*.json | 123 | 1099-INTs |
| tax_forms/1099_div/*.json | 69 | 1099-DIVs |
| tax_forms/1099_misc/*.json | 20 | 1099-MISCs |
| tax_forms/1120s/*.json | 52 | Past S-Corp returns with embedded K-1s |
| tax_forms/1065/*.json | 52 | Past partnership returns with embedded K-1s |

Total synthetic tax form files: 518

## NOT included (your agents generate these)

- Document expectations / missing-doc lists
- Task queue / assignments / plans
- Profitability / quadrant / margin scores
- Churn risk, responsiveness scores
- Unsent reminders

## Correlation

Every record references `client_id` (C0001–C0150) and/or `staff_id`.

Key correlations:
- Each `document_receipt_history` entry for a past year has `linked_tax_form_files`
  pointing to the actual JSON(s) that were received
- Each email has `documents_referenced` and `documents_attached` — these
  match document_types that appear in the receipt history
- Each meeting's topic matches the client's entity_type (e.g., 1120-S
  basis discussion only for S-Corps; partnership dissolution only for Partnerships)
- Work log "is_document_chasing" entries are more frequent for clients with
  slower response patterns (visible in their email/receipt timing)

## For the W-2 OCR demo

Grab one synthetic W-2 image from `singhsays/fake-w2-us-tax-form-dataset`
on HuggingFace. The W-2 JSON files in `tax_forms/w2/` represent what the
structured extraction output should look like.
