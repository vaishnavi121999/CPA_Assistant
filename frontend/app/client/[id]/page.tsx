"use client";

import { useEffect, useState, useCallback } from "react";
import { useRouter, useParams } from "next/navigation";
import {
  fde,
  type ClientDetail,
  type ClientIntelligence,
  type FdeReport,
  type FdeDep,
} from "@/lib/api";

// ─── Tiny primitives ──────────────────────────────────────────────────────────

function Spinner({ size = 5 }: { size?: number }) {
  return (
    <div
      className="animate-spin rounded-full border-2"
      style={{
        width: size * 4,
        height: size * 4,
        borderColor: "var(--border-hi)",
        borderTopColor: "var(--amber)",
      }}
    />
  );
}

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <div className="mono text-xs mb-3 font-semibold tracking-widest" style={{ color: "var(--text-dim)" }}>
      {children}
    </div>
  );
}

function EmptyState({ msg }: { msg: string }) {
  return (
    <div className="flex items-center justify-center py-12">
      <div className="mono text-xs text-center" style={{ color: "var(--text-dim)" }}>{msg}</div>
    </div>
  );
}

function StatCard({
  label, value, color, sub, loading,
}: { label: string; value: string | number; color: string; sub?: string; loading?: boolean }) {
  return (
    <div className="card p-4">
      <div className="mono text-xs mb-1" style={{ color: "var(--text-dim)" }}>{label}</div>
      {loading
        ? <div className="h-7 w-24 rounded animate-pulse" style={{ background: "var(--surface-3)" }} />
        : <div className="display font-bold text-2xl" style={{ color }}>{value}</div>
      }
      {sub && <div className="mono text-xs mt-1" style={{ color: "var(--text-dim)" }}>{sub}</div>}
    </div>
  );
}

function DeadlineChip({ card }: { card: { days_to_deadline: number; on_extension: boolean } }) {
  const days = card.days_to_deadline;
  if (days < 0) {
    return (
      <span className="badge badge-red mono text-xs">
        {Math.abs(days)}d overdue{card.on_extension ? " ext" : ""}
      </span>
    );
  }
  const color = days <= 21 ? "var(--red)" : days <= 60 ? "var(--amber)" : "var(--text-muted)";
  return (
    <span className="mono text-xs" style={{ color }}>
      {days}d{card.on_extension ? " (ext)" : ""}
    </span>
  );
}

// ─── Formatters ───────────────────────────────────────────────────────────────

const fmtPct = (n: number) => `${Math.round(n)}%`;
const fmt$ = (n: number) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(n);
const fmtH = (n: number) => `${n.toFixed(1)}h`;
const riskColor = (s: number) => s > 70 ? "var(--red)" : s > 40 ? "var(--amber)" : "var(--emerald)";

// ─── Tab types ────────────────────────────────────────────────────────────────

type Tab = "overview" | "deps" | "intelligence" | "email";

// ─── Overview Tab ─────────────────────────────────────────────────────────────

function OverviewTab({
  detail,
  actionItems, aiLoading, onGenerateActions,
}: {
  detail: ClientDetail;
  actionItems: { status: string; report: FdeReport["content"] | null } | null;
  aiLoading: boolean;
  onGenerateActions: () => void;
}) {
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-4 gap-4">
        <StatCard
          label="PBC COMPLETION"
          value={fmtPct(detail.pbc_completion_pct)}
          color={detail.pbc_completion_pct >= 100 ? "var(--emerald)" : detail.pbc_completion_pct >= 50 ? "var(--amber)" : "var(--red)"}
          sub={`${detail.pbc_received}/${detail.pbc_total} docs`}
        />
        <StatCard label="ANNUAL FEE" value={fmt$(detail.annual_fee)} color="var(--text)" />
        <StatCard
          label="DAYS TO DEADLINE"
          value={detail.days_to_deadline < 0 ? `${Math.abs(detail.days_to_deadline)}d past` : `${detail.days_to_deadline}d`}
          color={detail.days_to_deadline < 0 ? "var(--red)" : detail.days_to_deadline <= 21 ? "var(--amber)" : "var(--text)"}
          sub={detail.on_extension ? `Extension · orig ${detail.original_deadline}` : `Deadline: ${detail.deadline}`}
        />
        <StatCard
          label="BUDGETED HOURS"
          value={fmtH(detail.budgeted_hours ?? 0)}
          color="var(--blue)"
          sub={`$${detail.engagement_billing_rate ?? 0}/hr`}
        />
      </div>

      {/* PBC bar */}
      <div className="card p-5">
        <div className="flex items-center justify-between mb-2">
          <SectionLabel>Pre-Filing Checklist Progress</SectionLabel>
          <span className="mono text-xs" style={{ color: "var(--text-dim)" }}>
            {detail.pbc_received} of {detail.pbc_total} documents received
          </span>
        </div>
        <div className="progress-bar h-3 rounded-full overflow-hidden">
          <div
            className="progress-fill h-3 rounded-full transition-all"
            style={{
              width: `${Math.min(detail.pbc_completion_pct, 100)}%`,
              background: detail.pbc_completion_pct >= 100
                ? "var(--emerald)"
                : detail.pbc_completion_pct >= 50
                  ? "var(--amber)"
                  : "var(--red)",
            }}
          />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-5">
        {/* Contact */}
        <div className="card p-5 space-y-3">
          <SectionLabel>Contact</SectionLabel>
          {([
            ["Contact", `${detail.primary_contact_name} · ${detail.primary_contact_title}`],
            ["Email", detail.email],
            ["Phone", detail.phone],
            ["Preferred", detail.preferred_comm],
            ["Portal", detail.portal_access ? "Active" : "No portal"],
            ["State", detail.state],
            ["City", detail.city],
          ] as [string, string][]).map(([k, v]) => (
            <div key={k} className="flex justify-between gap-2">
              <span className="mono text-xs shrink-0" style={{ color: "var(--text-dim)" }}>{k}</span>
              <span className="text-xs text-right" style={{ color: "var(--text-muted)" }}>{v ?? "—"}</span>
            </div>
          ))}
        </div>

        {/* Engagement */}
        <div className="card p-5 space-y-3">
          <SectionLabel>Engagement</SectionLabel>
          {([
            ["Preparer", `${detail.preparer_name} (${detail.preparer_id})`],
            ["Manager", detail.manager_name],
            ["Partner", detail.partner_name],
            ["Industry", detail.industry],
            ["Services", detail.services?.join(", ")],
            ["FYE", detail.fye],
            ["Client Since", detail.client_since],
            ["Primary Form", detail.primary_form],
            ["On Extension", detail.on_extension ? "Yes" : "No"],
          ] as [string, string | undefined][]).map(([k, v]) => (
            <div key={k} className="flex justify-between gap-2">
              <span className="mono text-xs shrink-0" style={{ color: "var(--text-dim)" }}>{k}</span>
              <span className="text-xs text-right" style={{ color: "var(--text-muted)" }}>{v ?? "—"}</span>
            </div>
          ))}
        </div>
      </div>

      {/* Action Items */}
      <div className="card p-5">
        <div className="flex items-center justify-between mb-4">
          <SectionLabel>Action Items</SectionLabel>
          <button
            onClick={onGenerateActions}
            disabled={aiLoading}
            className="btn btn-ghost text-xs flex items-center gap-2"
          >
            {aiLoading ? <><Spinner size={3} />Generating…</> : "Refresh AI Actions"}
          </button>
        </div>
        {actionItems?.report?.recommended_actions?.length ? (
          <div className="space-y-2">
            {actionItems.report.recommended_actions.map((a, i) => (
              <div key={i} className="flex gap-3 items-start p-3 rounded-lg" style={{ background: "var(--surface-2)" }}>
                <span className={`badge badge-${a.priority === "HIGH" ? "red" : a.priority === "MEDIUM" ? "amber" : "dim"} shrink-0 mt-0.5`}>
                  {a.priority}
                </span>
                <span className="text-sm" style={{ color: "var(--text-muted)" }}>{a.action}</span>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState msg="No action items — click Refresh AI Actions to generate." />
        )}
      </div>
    </div>
  );
}

// ─── Dependencies Tab ─────────────────────────────────────────────────────────

function DepsTab({
  detail, onMarkReceived,
}: {
  detail: ClientDetail;
  onMarkReceived: (depId: string) => void;
}) {
  const received = detail.dependencies.filter(d => d.status === "received").length;
  const pending = detail.dependencies.filter(d => d.status === "pending").length;

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-3 gap-4">
        <StatCard label="TOTAL DEPS" value={detail.dependencies.length} color="var(--text)" />
        <StatCard label="RECEIVED" value={received} color="var(--emerald)" />
        <StatCard label="PENDING" value={pending} color="var(--amber)" />
      </div>

      <div className="card overflow-hidden">
        <table className="data-table w-full">
          <thead>
            <tr>
              <th>Document</th>
              <th>Form</th>
              <th>Status</th>
              <th>Due</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {detail.dependencies.map(dep => (
              <tr key={dep.dep_id}>
                <td>
                  <div className="text-sm font-medium" style={{ color: "var(--text)" }}>{dep.document_type}</div>
                  <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>{dep.dep_id}</div>
                </td>
                <td><span className="mono text-xs">{dep.for_form}</span></td>
                <td>
                  <span className={`badge badge-${dep.status === "received" ? "green" : dep.status === "overdue" ? "red" : "amber"}`}>
                    {dep.status}
                  </span>
                </td>
                <td><span className="mono text-xs">{dep.due_date ?? "—"}</span></td>
                <td>
                  {dep.status === "pending" && (
                    <button
                      onClick={() => onMarkReceived(dep.dep_id)}
                      className="btn btn-emerald text-xs"
                    >
                      Mark Received
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ─── Intelligence Tab ─────────────────────────────────────────────────────────

function IntelligenceTab({
  intel, intelLoading, onRefresh,
}: {
  intel: ClientIntelligence | null;
  intelLoading: boolean;
  onRefresh: () => void;
}) {
  return (
    <div className="space-y-5">
      <div className="flex justify-end">
        <button
          onClick={onRefresh}
          disabled={intelLoading}
          className="btn btn-ghost text-xs flex items-center gap-2"
        >
          {intelLoading ? <><Spinner size={3} />Analyzing…</> : "Re-analyze (LLM)"}
        </button>
      </div>

      {intelLoading && <div className="flex justify-center py-16"><Spinner size={10} /></div>}

      {intel && !intelLoading && (
        <div className="space-y-5">
          {/* Risk score */}
          <div className="card p-6 flex items-center gap-6">
            <div className="text-center shrink-0">
              <div className="display font-bold text-5xl" style={{ color: riskColor(intel.flight_risk_score) }}>
                {intel.flight_risk_score}
              </div>
              <div className="mono text-xs mt-1" style={{ color: "var(--text-dim)" }}>/ 100 FLIGHT RISK</div>
            </div>
            <div className="flex-1">
              <div className="progress-bar mb-2">
                <div
                  className="progress-fill"
                  style={{ width: `${intel.flight_risk_score}%`, background: riskColor(intel.flight_risk_score) }}
                />
              </div>
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>{intel.flight_risk_rationale}</p>
            </div>
            {intel.cached && (
              <div className="mono text-xs shrink-0" style={{ color: "var(--text-dim)" }}>
                📋 Cached<br />{intel.generated_at?.slice(0, 10)}
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 gap-5">
            {intel.red_flags?.length > 0 && (
              <div className="card p-5">
                <div className="mono text-xs mb-3 font-semibold" style={{ color: "var(--red)" }}>⚠ RED FLAGS</div>
                <div className="space-y-2">
                  {intel.red_flags.map((f, i) => (
                    <div key={i} className="card-2 p-3 text-sm" style={{ color: "var(--text-muted)" }}>{f}</div>
                  ))}
                </div>
              </div>
            )}
            {intel.recent_firm_changes?.length > 0 && (
              <div className="card p-5">
                <div className="mono text-xs mb-3 font-semibold" style={{ color: "var(--text-dim)" }}>RECENT CHANGES</div>
                <div className="space-y-2">
                  {intel.recent_firm_changes.map((c, i) => (
                    <div key={i} className="card-2 p-3 text-sm" style={{ color: "var(--text-muted)" }}>{c}</div>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="card p-5 space-y-4">
            <div>
              <div className="mono text-xs mb-2" style={{ color: "var(--text-dim)" }}>COMMUNICATION PREFERENCES</div>
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>{intel.communication_preferences}</p>
            </div>
            {intel.quirks_and_sensitivities && (
              <div>
                <div className="mono text-xs mb-2" style={{ color: "var(--text-dim)" }}>QUIRKS & SENSITIVITIES</div>
                <p className="text-sm" style={{ color: "var(--text-muted)" }}>{intel.quirks_and_sensitivities}</p>
              </div>
            )}
          </div>

          {intel.recommended_actions?.length > 0 && (
            <div className="card p-5">
              <div className="mono text-xs mb-3" style={{ color: "var(--text-dim)" }}>RECOMMENDED ACTIONS</div>
              <div className="space-y-2">
                {intel.recommended_actions.map((a, i) => (
                  <div key={i} className="flex gap-3 items-start p-3 rounded-lg" style={{ background: "var(--surface-2)" }}>
                    <span className={`badge badge-${a.priority === "HIGH" ? "red" : a.priority === "MEDIUM" ? "amber" : "dim"} shrink-0 mt-0.5`}>
                      {a.priority}
                    </span>
                    <span className="text-sm" style={{ color: "var(--text-muted)" }}>{a.action}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {!intel && !intelLoading && (
        <div className="card p-8 text-center space-y-4">
          <div className="display font-bold text-lg mb-1" style={{ color: "var(--text)" }}>No Cached Intelligence</div>
          <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>This client has not been analyzed yet.</div>
          <button onClick={onRefresh} disabled={intelLoading} className="btn btn-primary flex items-center gap-2 mx-auto">
            {intelLoading ? <><Spinner size={3} />Analyzing…</> : "Generate Intelligence (LLM)"}
          </button>
          <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>⚠ This will consume LLM credits</div>
        </div>
      )}
    </div>
  );
}

// ─── Email Tab ────────────────────────────────────────────────────────────────

function EmailTab({ clientId }: { clientId: string }) {
  const [draft, setDraft] = useState<{ email_subject: string; email_body: string; ai_reasoning: string } | null>(null);
  const [draftLoading, setDraftLoading] = useState(false);
  const [sendStatus, setSendStatus] = useState<"idle" | "sending" | "sent" | "error">("idle");

  // Editable copies
  const [editSubject, setEditSubject] = useState("");
  const [editBody, setEditBody] = useState("");
  const [editing, setEditing] = useState(false);

  const loadDraft = async () => {
    setDraftLoading(true); setDraft(null); setSendStatus("idle"); setEditing(false);
    try {
      const r = await fde.getPbcDraft(clientId);
      setDraft(r.smart_draft);
      setEditSubject(r.smart_draft.email_subject);
      setEditBody(r.smart_draft.email_body);
    } finally { setDraftLoading(false); }
  };

  const sendDraft = async () => {
    setSendStatus("sending");
    try { await fde.sendSmartFollowup(clientId); setSendStatus("sent"); }
    catch { setSendStatus("error"); }
  };

  const saveEdits = () => {
    if (!draft) return;
    setDraft({ ...draft, email_subject: editSubject, email_body: editBody });
    setEditing(false);
  };

  return (
    <div className="space-y-5">
      <div>
        <button onClick={loadDraft} disabled={draftLoading} className="btn btn-primary flex items-center gap-2">
          {draftLoading ? <><Spinner size={3} />Drafting…</> : "Generate PBC Email Draft"}
        </button>
      </div>

      {draft && (
        <div className="card p-6 space-y-4" style={{ borderColor: "rgba(45,120,240,0.3)" }}>
          {/* Header row */}
          <div className="flex items-center justify-between">
            <div className="mono text-xs font-semibold" style={{ color: "var(--blue)" }}>PBC EMAIL DRAFT</div>
            <button
              onClick={() => editing ? saveEdits() : setEditing(true)}
              className="btn btn-ghost text-xs"
            >
              {editing ? "Save Edits" : "Edit Draft"}
            </button>
          </div>

          {/* Subject */}
          <div>
            <div className="mono text-xs mb-1.5" style={{ color: "var(--text-dim)" }}>SUBJECT</div>
            {editing ? (
              <input
                className="field w-full text-sm font-medium"
                value={editSubject}
                onChange={e => setEditSubject(e.target.value)}
              />
            ) : (
              <div className="text-base font-semibold" style={{ color: "var(--text)" }}>{draft.email_subject}</div>
            )}
          </div>

          {/* Body */}
          <div>
            <div className="mono text-xs mb-2" style={{ color: "var(--text-dim)" }}>BODY</div>
            {editing ? (
              <textarea
                className="field w-full text-sm leading-relaxed"
                rows={12}
                value={editBody}
                onChange={e => setEditBody(e.target.value)}
                style={{ resize: "vertical", fontFamily: "inherit" }}
              />
            ) : (
              <pre
                className="text-sm whitespace-pre-wrap p-4 rounded-lg leading-relaxed"
                style={{ background: "var(--surface-2)", color: "var(--text-muted)", fontFamily: "inherit" }}
              >
                {draft.email_body}
              </pre>
            )}
          </div>

          {/* AI reasoning */}
          <div className="card-2 p-3 mono text-xs" style={{ color: "var(--text-dim)" }}>
            AI REASONING: {draft.ai_reasoning}
          </div>

          {/* Actions */}
          <div className="flex gap-3 pt-1">
            {editing ? (
              <>
                <button onClick={saveEdits} className="btn btn-primary text-xs">Save Edits</button>
                <button onClick={() => { setEditSubject(draft.email_subject); setEditBody(draft.email_body); setEditing(false); }} className="btn btn-ghost text-xs">Cancel</button>
              </>
            ) : (
              <>
                <button
                  onClick={sendDraft}
                  disabled={sendStatus === "sending" || sendStatus === "sent"}
                  className="btn btn-emerald flex items-center gap-2"
                >
                  {sendStatus === "sending" ? <><Spinner size={3} />Sending…</> : sendStatus === "sent" ? "✓ Sent" : "Send to Client"}
                </button>
                <button onClick={() => { setDraft(null); setSendStatus("idle"); }} className="btn btn-ghost text-xs">Discard</button>
              </>
            )}
          </div>

          {sendStatus === "error" && (
            <div className="mono text-xs" style={{ color: "var(--red)" }}>Send failed — check SMTP config</div>
          )}
        </div>
      )}

      {!draft && !draftLoading && (
        <EmptyState msg="Click 'Generate PBC Email Draft' to create a context-aware follow-up." />
      )}
    </div>
  );
}

// ─── Main Client Page ─────────────────────────────────────────────────────────

export default function ClientPage() {
  const router = useRouter();
  const params = useParams();
  const clientId = (params?.id as string ?? "").toUpperCase();

  const [detail, setDetail] = useState<ClientDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<Tab>("overview");

  const [intel, setIntel] = useState<ClientIntelligence | null>(null);
  const [intelLoading, setIntelLoading] = useState(false);

  const [actionItems, setActionItems] = useState<{ status: string; report: FdeReport["content"] | null } | null>(null);
  const [aiLoading, setAiLoading] = useState(false);

  useEffect(() => {
    if (!clientId) return;
    setLoading(true);
    Promise.all([
      fde.getClientDetail(clientId),
      fde.getActionItems(clientId).catch(() => null),
      fde.getClientIntelligence(clientId, false).catch(() => null),
    ]).then(([d, a, i]) => {
      setDetail(d);
      if (a) setActionItems(a);
      if (i) setIntel(i);
    }).finally(() => setLoading(false));
  }, [clientId]);

  const markReceived = useCallback(async (depId: string) => {
    await fde.markReceived(depId);
    const updated = await fde.getClientDetail(clientId);
    setDetail(updated);
  }, [clientId]);

  const refreshIntel = useCallback(async () => {
    setIntelLoading(true);
    try { setIntel(await fde.getClientIntelligence(clientId, true)); }
    finally { setIntelLoading(false); }
  }, [clientId]);

  const generateActions = useCallback(async () => {
    setAiLoading(true);
    try {
      await fde.generateActionItems(clientId);
      const r = await fde.getActionItems(clientId);
      setActionItems(r);
    } finally { setAiLoading(false); }
  }, [clientId]);

  const TABS: { id: Tab; label: string }[] = [
    { id: "overview",      label: "Overview"      },
    { id: "deps",          label: "Dependencies"  },
    { id: "intelligence",  label: "Intelligence"  },
    { id: "email",         label: "Email"         },
  ];

  const colBadgeColor = (col: string) =>
    col === "overdue_risk"   ? "badge-red"   :
    col === "ready_to_file"  ? "badge-green" : "badge-amber";

  return (
    <div className="min-h-screen" style={{ background: "var(--bg)" }}>

      {/* Sticky top bar */}
      <div
        className="sticky top-0 z-40 flex items-center gap-4 px-8 py-4"
        style={{ background: "var(--surface)", borderBottom: "1px solid var(--border)", backdropFilter: "blur(8px)" }}
      >
        <button
          onClick={() => router.back()}
          className="flex items-center gap-2 mono text-xs transition-colors"
          style={{ color: "var(--text-dim)" }}
          onMouseEnter={e => (e.currentTarget.style.color = "var(--text)")}
          onMouseLeave={e => (e.currentTarget.style.color = "var(--text-dim)")}
        >
          ← Back
        </button>

        <div className="w-px h-5" style={{ background: "var(--border)" }} />

        {loading ? (
          <div className="flex items-center gap-3"><Spinner size={4} /><span className="text-sm" style={{ color: "var(--text-muted)" }}>Loading…</span></div>
        ) : detail ? (
          <>
            <div>
              <div className="font-bold text-lg" style={{ color: "var(--text)", fontFamily: "'Syne', sans-serif" }}>
                {detail.name}
              </div>
              <div className="mono text-xs mt-0.5" style={{ color: "var(--text-dim)" }}>
                {detail.client_id} · {detail.entity_type} · {detail.primary_form}
              </div>
            </div>
            <span className={`badge ${colBadgeColor(detail.column)}`}>
              {detail.column?.replace(/_/g, " ")}
            </span>
            <DeadlineChip card={detail} />
            <div className="ml-auto flex items-center gap-4">
              <div className="text-right">
                <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>Preparer</div>
                <div className="text-sm font-medium" style={{ color: "var(--text)" }}>{detail.preparer_name}</div>
              </div>
              <div className="text-right">
                <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>PBC</div>
                <div
                  className="text-sm font-bold"
                  style={{
                    color: detail.pbc_completion_pct >= 100 ? "var(--emerald)"
                      : detail.pbc_completion_pct >= 50 ? "var(--amber)"
                      : "var(--red)",
                    fontFamily: "'IBM Plex Mono', monospace",
                  }}
                >
                  {fmtPct(detail.pbc_completion_pct)}
                </div>
              </div>
            </div>
          </>
        ) : (
          <span className="mono text-xs" style={{ color: "var(--red)" }}>Client not found: {clientId}</span>
        )}
      </div>

      {/* Tab bar */}
      {!loading && detail && (
        <div
          className="flex gap-0 px-8"
          style={{ background: "var(--surface)", borderBottom: "1px solid var(--border)" }}
        >
          {TABS.map(t => (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className="px-6 py-3.5 text-sm font-medium transition-all"
              style={{
                color: tab === t.id ? "var(--amber)" : "var(--text-dim)",
                borderBottom: tab === t.id ? "2px solid var(--amber)" : "2px solid transparent",
                background: "transparent",
              }}
            >
              {t.label}
              {t.id === "deps" && detail.dependencies.length > 0 && (
                <span
                  className="ml-2 mono text-xs px-1.5 py-0.5 rounded"
                  style={{ background: "var(--surface-3)", color: "var(--text-dim)" }}
                >
                  {detail.dependencies.filter(d => d.status === "pending").length} pending
                </span>
              )}
            </button>
          ))}
        </div>
      )}

      {/* Content */}
      <div className="p-8 max-w-6xl mx-auto">
        {loading && (
          <div className="flex items-center justify-center py-32">
            <Spinner size={12} />
          </div>
        )}

        {!loading && !detail && (
          <div className="flex items-center justify-center py-32">
            <div className="text-center">
              <div className="display font-bold text-2xl mb-2" style={{ color: "var(--red)" }}>Client not found</div>
              <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>{clientId}</div>
              <button onClick={() => router.back()} className="btn btn-ghost mt-6 text-xs">← Go back</button>
            </div>
          </div>
        )}

        {!loading && detail && (
          <>
            {tab === "overview" && (
              <OverviewTab
                detail={detail}
                actionItems={actionItems}
                aiLoading={aiLoading}
                onGenerateActions={generateActions}
              />
            )}
            {tab === "deps" && (
              <DepsTab detail={detail} onMarkReceived={markReceived} />
            )}
            {tab === "intelligence" && (
              <IntelligenceTab intel={intel} intelLoading={intelLoading} onRefresh={refreshIntel} />
            )}
            {tab === "email" && (
              <EmailTab clientId={clientId} />
            )}
          </>
        )}
      </div>
    </div>
  );
}
