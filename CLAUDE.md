# CPA Assistant

An AI assistant for CPA firms that reduces the compliance burden so accountants can spend more time on advisory work. All code written in this repo must serve that mission and must treat client data as regulated, sensitive information at every step.

---

## The core problem this product solves

Small and mid-size CPA firms are trapped in **compliance work** (data entry, document chasing, form prep) and cannot get to **advisory work** (the higher-margin, client-retaining work). Every feature in this codebase must be evaluated against a single question: does this move an accountant's time from compliance toward advisory?

---

## In-scope features (build ONLY these)

The authoritative scope is [ScopeAndFeatures.pdf](ScopeAndFeatures.pdf). In-scope items:

### 1. Data-entry automation

- Ingest client data (tax forms, W-2s, 1099s, statements, etc.) and **prefill** the accountant's working forms.
- **Flag for review** any field where extraction confidence is low or the value looks anomalous (out-of-range amounts, mismatched SSNs/EINs, date inconsistencies, duplicated entries).
- **Detect missing dependencies** from the client's identification set (e.g., a W-2 referenced on a prior return but not present this year).

### 2. Dependency-tracking agent

Tracks, per client, every document/data item the accountant needs to complete filings:

- a. Timely reminders auto-created whenever a new dependency is registered.
- b. **One-click** email to the client requesting missing documents.
- c. **Cron-style recurring reminders** at an accountant-chosen frequency and time.
- d. Proactive identification of **future** dependencies likely to be needed (e.g., bank statements to catch unaccounted expenses).
- e. Tracks **allotted vs. actual** time spent chasing documents and the associated **profit/loss margin**, surfacing these insights to execs.

### 3. Manual client reporting

- Generate summaries and reports from available client data; flag for accountant review before anything is finalized.
- Observe accountant behavior over time and maintain a `skills.md` that teaches the agent to produce better custom summaries for this firm's style.

---

### Directory Structure

frontend : All frontend related code goes here. Use next + tailwind
backend : All service connectors + agent orchestration goes here. Use python + django
agents : All the agents related code go here.

---

## External memory (Obsidian vault)

Vault path: ~/vault/projects/<my-project>/

### At session start

Read `_moc.md` to load project context, active decisions, open questions, recent sessions.

### During the session

- Before proposing architecture or design choices, check `decisions/` for an existing ADR. Cite it if found.
- If the task touches an open question in `questions/`, flag it.
- If I hit a bug that took real effort to solve, propose writing a gotcha.

### At session end

Write a session log to `sessions/YYYY-MM-DD-<my-project>.md` with frontmatter `type: session, project: <my-project>`, and sections: Did / Decided / Blocked on / Next session starts with.

### Maintaining \_moc.md

The `_moc.md` top section ("What this is" and "Stack") is the project's canonical description. Keep it current:

- If the project's purpose, phase, or key constraint changes during a session, update the "What this is" paragraph.
- If we add/remove a major dependency, framework, or service, update "Stack".
- Do not touch the Dataview query blocks below — they auto-populate.
- If "What this is" is empty or a placeholder, ask me once, then write it.

### When writing to the vault

- Every note needs YAML frontmatter: `type`, `project`, `status`, `created`, `updated`.
- One decision / question / gotcha per file. Atomic.
- Link related notes with `[[]]`.
- Never delete — mark `status: deprecated` or supersede with a new file.
- Naming: ADRs are `ADR-NNN-kebab-title.md`, sessions are `YYYY-MM-DD-<my-project>.md`, everything else is `Title Case.md`.

---

## Data security — non-negotiable rules

Client data here is **taxpayer data**: SSNs, ITINs, EINs, DOBs, wages, bank/brokerage balances, dependents' identities, K-1s, medical reimbursements. Treat every byte of it as regulated under **IRS Publication 4557 (Safeguarding Taxpayer Data)**, the **FTC Safeguards Rule / GLBA**, and applicable state privacy laws. When in doubt, choose the more restrictive option.

### Hard rules

1. **No client PII in prompts sent to external LLMs** unless the deployment is explicitly configured with a reviewed, contracted provider (zero-retention endpoint, BAA/DPA in place). Default path must assume PII **does not leave** the firm's controlled environment.
2. **No client PII in logs, stack traces, error messages, analytics, telemetry, crash reports, or screenshots.** Log identifiers (opaque client IDs, document IDs) — never names, SSNs, amounts, or raw document text.
3. **Never commit** real client data, sample tax forms with real numbers, `.env` files, API keys, database dumps, or exported CSVs. Use synthetic fixtures only. Add broad `.gitignore` entries before adding any data directory.
4. **Encrypt at rest and in transit.** TLS for every network hop; AES-256 (or platform-equivalent KMS) for stored documents and database fields containing PII. Never write PII to plain disk, even temporarily, without documented justification.
5. **Least privilege.** Every function, service account, and DB role gets the narrowest scope that works. No wildcard credentials. No shared admin accounts.
6. **Authentication & access control** are mandatory from day one — not a later hardening pass. Multi-tenant isolation must be enforced at the query layer (row-level or explicit `WHERE firm_id = ?`), not just the UI.
7. **Audit every access** to a client record: who, what client, what action, when. Audit logs are append-only and protected from the same access controls as the data.
8. **Retention & deletion.** Build with the assumption that clients can request deletion and that retention must match the firm's data-retention policy (typically 7 years for tax records, but firm-configurable). Soft-delete is not deletion.
9. **PII redaction before AI processing.** When a document or field must be sent to a model, pass through the redaction/tokenization layer first; de-tokenize only inside the trust boundary. Never bypass redaction "just for debugging."
10. **Secrets in a secrets manager**, never in source, never in `CLAUDE.md`, never in committed config. Rotate on any suspected exposure.
11. **Dependencies are supply chain.** Pin versions, review new packages before adding, prefer well-maintained libraries, run vulnerability scans. Do not add a dependency for a trivial helper.
12. **Email sending** (one-click / cron reminders) must: use a verified sender domain with SPF/DKIM/DMARC, never include client PII in the message body beyond what's strictly needed, support unsubscribe/opt-out where legally required, and log every send to the audit trail.
13. **Webhooks and inbound uploads** must validate signatures/authenticate the sender and scan uploaded files (type, size, malware) before touching them.
14. **No third-party analytics or session-replay tools** on pages that render client data.

### When writing code, before you ship

- Can any PII reach a log line, an error message, or a telemetry event? If yes, fix it.
- Can this query return another firm's / client's data if a parameter is wrong? If yes, add the scoping constraint and a test.
- Does this new network call send PII? If yes, document the provider, the contract, and the redaction applied.
- Does this new file path get committed? If yes, `.gitignore` it or make the fixture synthetic.

---

## Accounting-domain guardrails

- **Accuracy over helpfulness.** A wrong number is worse than an empty field. When confidence is low, **surface the uncertainty** to the accountant — do not guess.
- **Human-in-the-loop on every financial value.** The agent prefills and flags; the accountant approves. Nothing auto-files, auto-sends to tax authorities, or modifies the general ledger without explicit accountant confirmation.
- **Deterministic math.** Sums, tax calculations, and rollups are computed in code — not asked of an LLM. LLMs extract and classify; code arithmetic.
- **Preserve source.** Every extracted value keeps a pointer to the source document + page + region, so the accountant can verify in one click.
- **Immutable once filed.** Returns and reports that have been filed/sent to the client are read-only artifacts; corrections are versioned amendments, not in-place edits.
- **Time zones and dates.** Tax deadlines are date-sensitive and jurisdiction-sensitive. Store timestamps in UTC, render in the firm's configured zone, and never do naive date math across DST boundaries.
- **Currency.** Store money as integer minor units (or fixed-point decimal) — never as floats. Always carry the currency code.
- **Idempotency.** Document ingest, reminder sends, and report generation must be idempotent; re-running must not double-charge time, double-send emails, or duplicate records.

---

## Engineering practices

- Prefer editing existing files to creating new ones; do not scaffold speculative structure.
- Keep the stack boring and well-audited. Every new library is a security surface.
- Write tests for: (a) extraction confidence thresholds and flagging, (b) tenant isolation on every data-access path, (c) arithmetic rollups, (d) reminder scheduling edge cases (DST, weekends, holidays if configured), (e) PII redaction.
- Use synthetic fixtures that _look_ realistic (format, length) but contain no real identifiers. A good SSN fixture is `000-00-0000`-style; a good name fixture is `Test Client 001`.
- Code comments explain _why_, not _what_. Security-sensitive decisions (why a check exists, what threat it blocks) deserve a short comment.
- Do not add backwards-compatibility shims or feature flags for hypothetical futures.

---

## What to confirm with the user before doing

- Picking the LLM provider / deployment topology (affects whether PII can leave the boundary).
- Picking the database, storage, and email provider.
- Anything that writes to an external system on behalf of a client (sending an email, creating a calendar event).
- Any task that looks like it's edging into the out-of-scope "extra features" list.

---
