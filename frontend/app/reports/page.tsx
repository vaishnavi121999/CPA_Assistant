"use client";

import { useEffect, useState } from "react";
import { api, clients, type Client, type ReportDraft } from "@/lib/api";

export default function ReportsPage() {
  const [drafts, setDrafts] = useState<ReportDraft[]>([]);
  const [clientList, setClientList] = useState<Client[]>([]);
  const [loading, setLoading] = useState(true);
  const [finalizing, setFinalizing] = useState<Record<string, boolean>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [expanded, setExpanded] = useState<string | null>(null);

  // Generate panel state
  const [genClientId, setGenClientId] = useState("");
  const [genTaxYear, setGenTaxYear] = useState(2024);
  const [genTemplate, setGenTemplate] = useState("tax_summary");
  const [generating, setGenerating] = useState(false);
  const [genError, setGenError] = useState<string | null>(null);
  const [genResult, setGenResult] = useState<{ draft_id: string; content_length: number } | null>(null);

  useEffect(() => {
    Promise.all([
      api.get<ReportDraft[]>("/report-drafts"),
      clients.list(),
    ]).then(([d, c]) => {
      setDrafts(d);
      setClientList(c);
    }).finally(() => setLoading(false));
  }, []);

  async function handleGenerate() {
    if (!genClientId) return;
    setGenerating(true);
    setGenError(null);
    setGenResult(null);
    try {
      const res = await clients.generateReport(genClientId, genTaxYear, genTemplate);
      setGenResult({ draft_id: res.draft_id, content_length: res.content_length });
      // Refresh draft list to include the newly created draft
      const updated = await api.get<ReportDraft[]>("/report-drafts");
      setDrafts(updated);
      // Auto-expand the new draft
      setExpanded(res.draft_id);
    } catch (err) {
      setGenError(err instanceof Error ? err.message : "Report generation failed");
    } finally {
      setGenerating(false);
    }
  }

  async function handleFinalize(draft: ReportDraft) {
    setFinalizing((f) => ({ ...f, [draft.id]: true }));
    setErrors((e) => ({ ...e, [draft.id]: "" }));
    try {
      await api.post(`/report-drafts/${draft.id}/finalize`);
      const updated = await api.get<ReportDraft[]>("/report-drafts");
      setDrafts(updated);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to finalize";
      setErrors((e) => ({ ...e, [draft.id]: msg }));
    } finally {
      setFinalizing((f) => ({ ...f, [draft.id]: false }));
    }
  }

  if (loading) return <div className="p-8 text-gray-500">Loading…</div>;

  const statusBadge = (status: string) => {
    const colors: Record<string, string> = {
      draft: "bg-yellow-100 text-yellow-800",
      finalized: "bg-green-100 text-green-800",
    };
    return (
      <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${colors[status] ?? "bg-gray-100"}`}>
        {status === "draft" ? "Draft — Pending Review" : "Finalized"}
      </span>
    );
  };

  return (
    <div className="min-h-screen bg-gray-50 p-8">
      <div className="max-w-4xl mx-auto space-y-8">
        <div>
          <h1 className="text-3xl font-bold text-gray-900 mb-2">Reports</h1>
          <p className="text-gray-500">Generate and review AI-drafted client reports. All reports require accountant approval before finalization.</p>
        </div>

        {/* AI Report Generation Panel */}
        <div className="bg-white border border-indigo-100 rounded-lg p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-gray-900 mb-1">Generate Report with AI</h2>
          <p className="text-sm text-gray-500 mb-4">
            The report agent analyzes available extracted fields for this client and produces a structured markdown summary for accountant review.
          </p>
          <div className="flex flex-wrap gap-3 items-end mb-4">
            <div>
              <label className="block text-xs font-medium text-gray-600 mb-1">Client</label>
              <select
                value={genClientId}
                onChange={(e) => setGenClientId(e.target.value)}
                className="px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 min-w-[180px]"
              >
                <option value="">— Select client —</option>
                {clientList.map((c) => (
                  <option key={c.id} value={c.id}>{c.slug} ({c.entity_type})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-600 mb-1">Tax Year</label>
              <input
                type="number"
                value={genTaxYear}
                onChange={(e) => setGenTaxYear(parseInt(e.target.value))}
                min={2020} max={2025}
                className="px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 w-24"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-600 mb-1">Template</label>
              <select
                value={genTemplate}
                onChange={(e) => setGenTemplate(e.target.value)}
                className="px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="tax_summary">Tax Summary</option>
                <option value="engagement_letter">Engagement Letter</option>
                <option value="missing_items">Missing Items</option>
              </select>
            </div>
            <button
              onClick={handleGenerate}
              disabled={generating || !genClientId}
              className="px-4 py-2 bg-indigo-600 text-white text-sm rounded hover:bg-indigo-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors"
            >
              {generating ? "Generating…" : "Generate Report"}
            </button>
          </div>
          {genError && (
            <div className="text-sm text-red-600 bg-red-50 border border-red-200 px-3 py-2 rounded">{genError}</div>
          )}
          {genResult && (
            <div className="text-sm text-green-700 bg-green-50 border border-green-200 px-3 py-2 rounded">
              Report generated — {genResult.content_length} characters. Scroll down to review and finalize.
            </div>
          )}
        </div>

        {/* Draft List */}
        {drafts.length === 0 && (
          <div className="text-center py-16 text-gray-400">No reports found. Use the panel above to generate one.</div>
        )}

        <div className="grid gap-4">
          {drafts.map((draft) => (
            <div
              key={draft.id}
              className={`bg-white border rounded-lg shadow-sm overflow-hidden ${genResult?.draft_id === draft.id ? "border-indigo-300 ring-1 ring-indigo-200" : ""}`}
            >
              <div className="p-5">
                <div className="flex justify-between items-start gap-4">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <h2 className="text-lg font-semibold text-gray-900">
                        {draft.template.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())}
                      </h2>
                      {statusBadge(draft.status)}
                    </div>
                    <p className="text-sm text-gray-600">Client: <span className="font-medium">{draft.client_slug}</span></p>
                    <p className="text-sm text-gray-500">Created: {new Date(draft.created_at).toLocaleDateString()}</p>
                    {draft.finalized_at && (
                      <p className="text-sm text-gray-500">Finalized: {new Date(draft.finalized_at).toLocaleDateString()}</p>
                    )}
                  </div>
                  <div className="flex flex-col items-end gap-2 shrink-0">
                    <button
                      onClick={() => setExpanded(expanded === draft.id ? null : draft.id)}
                      className="px-3 py-1.5 border border-gray-300 text-gray-600 text-sm rounded hover:bg-gray-50 transition-colors"
                    >
                      {expanded === draft.id ? "Hide" : "Preview"}
                    </button>
                    {draft.status === "draft" && (
                      <button
                        onClick={() => handleFinalize(draft)}
                        disabled={finalizing[draft.id]}
                        className="px-4 py-2 bg-green-600 text-white text-sm rounded hover:bg-green-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors"
                      >
                        {finalizing[draft.id] ? "Finalizing…" : "Finalize"}
                      </button>
                    )}
                    {errors[draft.id] && (
                      <span className="text-xs text-red-600 max-w-[180px] text-right">{errors[draft.id]}</span>
                    )}
                  </div>
                </div>
              </div>

              {expanded === draft.id && (
                <div className="border-t border-gray-100 bg-gray-50 p-5">
                  <pre className="text-sm text-gray-700 whitespace-pre-wrap font-mono leading-relaxed max-h-96 overflow-y-auto">
                    {draft.content}
                  </pre>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
