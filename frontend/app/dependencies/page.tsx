"use client";

import { useEffect, useState } from "react";
import { api, clients, documents, type Client, type Dependency, type DependencySuggestion } from "@/lib/api";

type EmailStatus = { id: string; state: "sending" | "sent" | "error"; message?: string };

export default function DependenciesPage() {
  const [deps, setDeps] = useState<Dependency[]>([]);
  const [clientList, setClientList] = useState<Client[]>([]);
  const [loading, setLoading] = useState(true);
  const [emailStatuses, setEmailStatuses] = useState<Record<string, EmailStatus>>({});

  // Agent panel state
  const [agentClientId, setAgentClientId] = useState("");
  const [agentTaxYear, setAgentTaxYear] = useState(2024);
  const [suggesting, setSuggesting] = useState(false);
  const [suggestions, setSuggestions] = useState<DependencySuggestion[] | null>(null);
  const [agentError, setAgentError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedCount, setSavedCount] = useState<number | null>(null);

  useEffect(() => {
    Promise.all([
      api.get<Dependency[]>("/dependencies"),
      clients.list(),
    ]).then(([d, c]) => {
      setDeps(d);
      setClientList(c);
    }).finally(() => setLoading(false));
  }, []);

  async function handleSendEmail(dep: Dependency) {
    setEmailStatuses((s) => ({ ...s, [dep.id]: { id: dep.id, state: "sending" } }));
    try {
      await documents.dependencies.sendEmail(dep.id);
      setEmailStatuses((s) => ({ ...s, [dep.id]: { id: dep.id, state: "sent" } }));
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to send";
      setEmailStatuses((s) => ({ ...s, [dep.id]: { id: dep.id, state: "error", message } }));
    }
  }

  async function handleSuggest() {
    if (!agentClientId) return;
    setSuggesting(true);
    setSuggestions(null);
    setAgentError(null);
    setSavedCount(null);
    try {
      const res = await clients.suggestDependencies(agentClientId, agentTaxYear, false);
      setSuggestions(res.suggestions);
    } catch (err) {
      setAgentError(err instanceof Error ? err.message : "Agent failed");
    } finally {
      setSuggesting(false);
    }
  }

  async function handleSaveAll() {
    if (!agentClientId || !suggestions) return;
    setSaving(true);
    try {
      const res = await clients.suggestDependencies(agentClientId, agentTaxYear, true);
      setSavedCount(res.created_dependency_ids.length);
      // Refresh dependency list
      const updated = await api.get<Dependency[]>("/dependencies");
      setDeps(updated);
    } catch (err) {
      setAgentError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <div className="p-8 text-gray-500">Loading…</div>;

  const statusBadge = (dep: Dependency) => {
    const colors: Record<string, string> = {
      pending: "bg-yellow-100 text-yellow-800",
      requested: "bg-blue-100 text-blue-800",
      received: "bg-purple-100 text-purple-800",
      complete: "bg-green-100 text-green-800",
      cancelled: "bg-gray-100 text-gray-600",
    };
    return (
      <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${colors[dep.status] ?? "bg-gray-100"}`}>
        {dep.status}
      </span>
    );
  };

  const confidenceColor = (conf: number) =>
    conf >= 0.8 ? "text-green-700 bg-green-50" : conf >= 0.5 ? "text-yellow-700 bg-yellow-50" : "text-gray-500 bg-gray-50";

  return (
    <div className="min-h-screen bg-gray-50 p-8">
      <div className="max-w-4xl mx-auto space-y-8">
        <div>
          <h1 className="text-3xl font-bold text-gray-900 mb-2">Dependencies</h1>
          <p className="text-gray-500">Track outstanding document requests for each client.</p>
        </div>

        {/* AI Dependency Suggestion Panel */}
        <div className="bg-white border border-indigo-100 rounded-lg p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-gray-900 mb-1">AI Dependency Suggestions</h2>
          <p className="text-sm text-gray-500 mb-4">
            Select a client and tax year — the dependency agent will predict which documents they are likely to need.
          </p>
          <div className="flex flex-wrap gap-3 items-end mb-4">
            <div>
              <label className="block text-xs font-medium text-gray-600 mb-1">Client</label>
              <select
                value={agentClientId}
                onChange={(e) => setAgentClientId(e.target.value)}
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
                value={agentTaxYear}
                onChange={(e) => setAgentTaxYear(parseInt(e.target.value))}
                min={2020} max={2025}
                className="px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 w-24"
              />
            </div>
            <button
              onClick={handleSuggest}
              disabled={suggesting || !agentClientId}
              className="px-4 py-2 bg-indigo-600 text-white text-sm rounded hover:bg-indigo-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors"
            >
              {suggesting ? "Analyzing…" : "Suggest Dependencies"}
            </button>
          </div>

          {agentError && (
            <div className="text-sm text-red-600 bg-red-50 border border-red-200 px-3 py-2 rounded mb-3">{agentError}</div>
          )}

          {suggestions && (
            <div>
              <div className="flex items-center justify-between mb-3">
                <p className="text-sm text-gray-700 font-medium">{suggestions.length} suggestions from AI agent</p>
                {suggestions.length > 0 && (
                  <button
                    onClick={handleSaveAll}
                    disabled={saving}
                    className="px-3 py-1.5 text-sm bg-green-600 text-white rounded hover:bg-green-700 disabled:bg-gray-300 transition-colors"
                  >
                    {saving ? "Saving…" : "Save High-Confidence to Dependencies"}
                  </button>
                )}
              </div>
              {savedCount !== null && (
                <p className="text-sm text-green-700 mb-3">{savedCount} dependency record(s) created.</p>
              )}
              <div className="space-y-2">
                {suggestions.map((s, i) => (
                  <div key={i} className={`flex items-start gap-3 px-3 py-2 rounded ${confidenceColor(s.confidence)}`}>
                    <span className="text-xs font-bold w-10 shrink-0 mt-0.5">{Math.round(s.confidence * 100)}%</span>
                    <div>
                      <p className="text-sm font-semibold">{s.kind}</p>
                      <p className="text-xs opacity-80">{s.reason}</p>
                    </div>
                    <span className="ml-auto shrink-0 text-xs font-medium">{s.priority}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Dependency List */}
        {deps.length === 0 && (
          <div className="text-center py-16 text-gray-400">No dependencies found.</div>
        )}

        <div className="grid gap-4">
          {deps.map((dep) => {
            const es = emailStatuses[dep.id];
            return (
              <div key={dep.id} className="bg-white border rounded-lg p-5 shadow-sm">
                <div className="flex justify-between items-start gap-4">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <h2 className="text-lg font-semibold text-gray-900 uppercase tracking-wide">{dep.kind}</h2>
                      {statusBadge(dep)}
                    </div>
                    <p className="text-sm text-gray-600">Client: <span className="font-medium">{dep.client_slug}</span></p>
                    <p className="text-sm text-gray-600">Tax Year: {dep.tax_year}</p>
                    {dep.due_at && (
                      <p className="text-sm text-gray-600">
                        Due: {new Date(dep.due_at).toLocaleDateString()}
                      </p>
                    )}
                    {dep.notes && <p className="text-sm text-gray-500 mt-1 italic">{dep.notes}</p>}
                  </div>
                  <div className="flex flex-col items-end gap-2 shrink-0">
                    <button
                      onClick={() => handleSendEmail(dep)}
                      disabled={es?.state === "sending" || dep.status === "complete" || dep.status === "cancelled"}
                      className="px-4 py-2 bg-blue-600 text-white text-sm rounded hover:bg-blue-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors"
                    >
                      {es?.state === "sending" ? "Sending…" : "Send Email"}
                    </button>
                    {es?.state === "sent" && (
                      <span className="text-xs text-green-600 font-medium">✓ Email sent</span>
                    )}
                    {es?.state === "error" && (
                      <span className="text-xs text-red-600" title={es.message}>✗ Failed</span>
                    )}
                  </div>
                </div>
                {dep.reminders.length > 0 && (
                  <div className="mt-3 pt-3 border-t border-gray-100 text-xs text-gray-400">
                    {dep.reminders.length} reminder{dep.reminders.length !== 1 ? "s" : ""} scheduled
                    · Next: {new Date(dep.reminders[0].next_fire_at).toLocaleString()}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
