# Context

- Product mission: move CPA firm time from compliance work (data entry, document chasing) to advisory work (higher-margin, client-retaining). Every feature evaluated against this. (2026-04-18)
- The backend is a FastAPI service (port 8000). All persistence uses flat JSON files in backend/store/ (JSON cache layer) — no database. Source data lives in mock_data/cpa_demo_data/. (2026-04-18)
- Mock data lives in mock_data/cpa_demo_data (JSON files: clients.json, staff.json, etc.). Synthetic fixtures only — no real client PII ever committed. (2026-04-18)
- data_requirements.md tracks data gaps discovered during implementation that need new mock data generated. (2026-04-18)
- User will generate missing mock data (budgeted_hours, required_documents.json, firm_config.json) themselves — do not generate it without being asked. (2026-04-18)
- Human-in-the-loop is non-negotiable: reports, advisory insights, and financial values must go through accountant review before any action. (2026-04-18)
