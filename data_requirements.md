# Data Requirements & Schema Gaps

*As discovered during the development of Firm-Brain OS Features 1-6.*

The current `mock_data/cpa_demo_data/` directory lacks several critical operational fields required to run a fully deterministic AI engine without any mathematical mocking. Once development is complete, please update the Python Faker scripts to generate these fields.

## 1. Missing Financial Ledgers (Revenue)
**Issue:** The dataset contains an `invoice_index.json` which tracks AP (Accounts Payable / Expenses), but there is zero AR (Accounts Receivable / Revenue) data or YTD Trial Balance data.
**Required Fields/Files:** 
- A `revenue_index.json` or `deposits.json` file.
- Or, append `ytd_revenue` and `ytd_expenses` directly to `clients.json`.
**Temporary Workaround for F6:** The Tax Engine (F6) will calculate exact YTD Expenses from `invoice_index.json`, but will have to mock `YTD Revenue = Total Expenses * 1.8` until the generator is updated.

## 2. Missing PBC (Prepared By Client) Deadline Tracking
**Issue:** In `document_receipt_history.json`, we have `received_date` (e.g., "2024-01-15"). However, we don't have an `expected_date` or `due_date`. 
**Required Fields/Files:**
- Add `expected_date` to `document_receipt_history.json` objects.
**Temporary Workaround for F3:** To calculate Flight Risk / Responsiveness, we will assume standard firm deadlines (e.g., Q1 documents are expected by Jan 10) and calculate lateness against `received_date`.

## 3. Burnout/Margin Data Links
**Issue:** `work_log.json` records staff hours brilliantly, but it doesn't map to a `budgeted_hours` threshold for the client engagement. We cannot calculate realization gaps accurately without it.
**Required Fields/Files:**
- Add `budgeted_hours` or `fixed_fee_amount` to `clients.json`.

## 4. Missing PBC Target Ledger
**Issue:** Without knowing exactly how many documents a client *should* submit (e.g. 5 K-1s and 2 W-2s), Firm-Brain cannot calculate an absolute "PBC Completion Percentage" (100% ready for tax prep). 
**Required Fields/Files:**
- Create a `required_documents.json` matching `client_id` with expected arrays.
**Temporary Workaround for F8:** The Autonomous Dispatcher will weight workload by `annual_fee` complexity rather than "PBC completion status."

## 5. Raw Unstructured Bank Feeds
**Issue:** `invoice_index.json` is completely formatted with clean `expense_category` data. We need completely raw, messy bank feeds to test "Shoebox" NLP classification capabilities.
**Required Fields/Files:**
- Generate an `unstructured_bank_feed.csv` file mapping messy memo strings (`"AMZN Mktp US*8Q1"`) to transaction amounts.
**Temporary Workaround for F9:** I am generating a synthetic `unstructured_bank_feed.csv` file in `mock_data/cpa_demo_data` to prove the classification NLP engine.

---

## 6. Budgeted Hours per Client Engagement
**Issue:** `margin_engine.py` computes realization gap = actual hours − budgeted hours. Currently there is no `budgeted_hours` field, so the engine proxies it as `annual_fee / $200`. This over/under-estimates for non-standard rates or fixed-fee engagements.
**Required Fields/Files:**
- Add `budgeted_hours` (float) to each object in `clients.json`.
- Optionally add `engagement_billing_rate` (float, $/hr) per client to replace the hardcoded $200 default.
**Used by:** `pipeline/margin_engine.py` → `/api/executive/doc-chasing-margin`, `/api/margin/client/{client_id}`

## 7. Per-Client Required Document Overrides
**Issue:** `dependency_engine.py` uses a hardcoded `FORM_CHECKLISTS` per form type. Real firms have per-client overrides (FBAR for foreign accounts, Schedule E for rentals, etc.).
**Required Fields/Files:**
- Create `required_documents.json`: array of `{ "client_id": "C0001", "tax_year": 2024, "additional_documents": ["FBAR (FinCEN 114)"] }`.
- `bootstrap_client_dependencies()` should merge these overrides into the standard checklist.
**Used by:** `pipeline/dependency_engine.py` → `/api/dependencies/bootstrap/{client_id}`

## 8. Firm Configuration
**Issue:** Firm name and sender address are hard-coded in `email_engine.py` with env var fallback. Should come from a config file.
**Required Fields/Files:**
- Create `firm_config.json`: `{ "firm_name": "Hartwell Brenner LLP", "smtp_from_name": "...", "default_tax_year": 2024 }`.
**Used by:** `pipeline/email_engine.py`
