"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { useRouter } from "next/navigation";
import {
  fde,
  type FdeDep, type MarginReport, type MarginClient,
  type ClientIntelligence, type FdeReport, type ClientReminders,
  type BootstrapResult, type StaffMember, type KanbanCard,
  type StaffWorkload, type ExecKanban, type CronSchedule,
  type FrequencySuggestion, type IntelligenceSummary,
  type LegislativeRule, type LegislativeScanResult,
  ocrW2, type W2OcrResult,
} from "@/lib/api";

// ─── App views ────────────────────────────────────────────────────────────────
type Perspective = "executive" | "staff";
type ExecView = "exec_kanban" | "exec_analytics" | "staff" | "boi_radar" | "ai";
type StaffView = "staff_kanban" | "reminders" | "ocr";
type AnyView = ExecView | StaffView;

// ─── Primitives ───────────────────────────────────────────────────────────────

function Spinner({ size = 4 }: { size?: number }) {
  return (
    <span
      className="inline-block border-2 border-current border-t-transparent rounded-full spin"
      style={{ width: size * 4, height: size * 4 }}
    />
  );
}

function fmt$(n: number) { return "$" + Math.round(n).toLocaleString("en-US"); }
function fmtH(n: number) { return n.toFixed(1) + "h"; }
function fmtPct(n: number) { return n.toFixed(1) + "%"; }

function SectionLabel({ children }: { children: React.ReactNode }) {
  return <div className="section-label mb-3">{children}</div>;
}

function EmptyState({ msg }: { msg: string }) {
  return (
    <div className="text-center py-12">
      <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>{msg}</div>
    </div>
  );
}

function ViewHeader({ title, sub, action }: { title: string; sub: string; action?: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between mb-6">
      <div>
        <h1 className="display font-bold text-2xl" style={{ color: "var(--text)" }}>{title}</h1>
        <p className="mono text-xs mt-1" style={{ color: "var(--text-muted)" }}>{sub}</p>
      </div>
      {action}
    </div>
  );
}

function StatCard({ label, value, sub, color = "var(--amber)", loading }: {
  label: string; value: React.ReactNode; sub?: string; color?: string; loading?: boolean;
}) {
  return (
    <div className="card p-5">
      <div className="mono text-xs mb-2" style={{ color: "var(--text-dim)" }}>{label}</div>
      <div className="display font-bold text-3xl" style={{ color }}>
        {loading ? <Spinner size={6} /> : value}
      </div>
      {sub && <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>{sub}</div>}
    </div>
  );
}

// ─── PBC Progress Bar ─────────────────────────────────────────────────────────

function PbcBar({ pct, received, total }: { pct: number; received?: number; total?: number }) {
  const color = pct >= 100 ? "var(--emerald)" : pct >= 50 ? "var(--amber)" : "var(--red)";
  return (
    <div>
      <div className="progress-bar mt-1">
        <div className="progress-fill" style={{ width: `${Math.min(pct, 100)}%`, background: color }} />
      </div>
      {received !== undefined && total !== undefined && total > 0 && (
        <div className="mono text-xs mt-0.5" style={{ color: "var(--text-dim)" }}>
          {received}/{total} docs
        </div>
      )}
    </div>
  );
}

// ─── Deadline chip ────────────────────────────────────────────────────────────

function DeadlineChip({ card }: { card: KanbanCard }) {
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

// ─── Kanban primitives ────────────────────────────────────────────────────────

const COLUMN_META: Record<string, { label: string; color: string; accent: string }> = {
  overdue_risk:  { label: "Overdue Risk",   color: "var(--red)",     accent: "rgba(232,64,96,0.12)"   },
  awaiting_docs: { label: "Awaiting Docs",  color: "var(--text-dim)",accent: "var(--surface-2)"        },
  docs_partial:  { label: "Docs Partial",   color: "var(--amber)",   accent: "rgba(232,151,10,0.07)"  },
  in_prep:       { label: "In Prep",        color: "var(--blue)",    accent: "rgba(45,120,240,0.07)"  },
  ready_to_file: { label: "Ready to File",  color: "var(--emerald)", accent: "rgba(14,184,118,0.07)"  },
};
const COLUMN_ORDER = ["overdue_risk", "awaiting_docs", "docs_partial", "in_prep", "ready_to_file"] as const;

function KanbanCardUI({
  card, compact = false, showRole = false, onOpen,
}: { card: KanbanCard; compact?: boolean; showRole?: boolean; onOpen?: (id: string) => void }) {
  return (
    <div
      className="card-2 p-3 mb-2 transition-all"
      style={{ cursor: onOpen ? "pointer" : "default" }}
      onClick={() => onOpen?.(card.client_id)}
    >
      <div className="flex items-start justify-between gap-2 mb-1">
        <div className="text-sm font-semibold leading-tight" style={{ color: "var(--text)" }}>
          {card.name}
        </div>
        <span className="mono text-xs shrink-0" style={{ color: "var(--text-dim)" }}>
          {card.primary_form}
        </span>
      </div>

      {/* client_id + staff_id line */}
      <div className="mono text-xs mb-1.5 flex items-center gap-2" style={{ color: "var(--text-dim)" }}>
        <span>{card.client_id}</span>
        {card.preparer_id && (
          <span style={{ color: "var(--blue)" }}>· {card.preparer_id}</span>
        )}
        {showRole && card.my_role && (
          <span style={{ color: "var(--text-dim)" }}>· {card.my_role}</span>
        )}
      </div>

      {!compact && (
        <div className="mono text-xs mb-1.5" style={{ color: "var(--text-dim)" }}>{card.entity_type}</div>
      )}

      <div className="flex items-center justify-between mb-1">
        <span className="mono text-xs" style={{ color: "var(--text-dim)" }}>
          PBC {fmtPct(card.pbc_completion_pct)}
          {card.pbc_total > 0 && ` · ${card.pbc_received}/${card.pbc_total}`}
        </span>
        <DeadlineChip card={card} />
      </div>
      <div className="progress-bar mt-1">
        <div
          className="progress-fill"
          style={{
            width: `${Math.min(card.pbc_completion_pct, 100)}%`,
            background: card.pbc_completion_pct >= 100 ? "var(--emerald)" : card.pbc_completion_pct >= 50 ? "var(--amber)" : "var(--red)",
          }}
        />
      </div>

      {!compact && (
        <div className="flex items-center justify-between mt-2">
          <span className="mono text-xs" style={{ color: "var(--text-muted)" }}>
            {fmt$(card.annual_fee)}
          </span>
          {card.preparer && (
            <span className="mono text-xs" style={{ color: "var(--text-dim)" }}>
              {card.preparer.split(" ")[0]}
            </span>
          )}
        </div>
      )}

      {card.realization_gap != null && card.realization_gap > 0 && (
        <div className="mt-1 mono text-xs" style={{ color: "var(--red)" }}>
          +{fmtH(card.realization_gap)} over budget
        </div>
      )}
    </div>
  );
}

function KanbanColumn({ colKey, cards, compact, onOpen }: {
  colKey: string; cards: KanbanCard[]; compact?: boolean; onOpen?: (id: string) => void;
}) {
  const meta = COLUMN_META[colKey];
  const [expanded, setExpanded] = useState(true);
  return (
    <div
      className="flex flex-col min-w-0"
      style={{ background: meta.accent, border: "1px solid var(--border)", borderRadius: 10, minHeight: 200 }}
    >
      <button
        className="flex items-center justify-between px-3 py-2.5 w-full"
        style={{ borderBottom: "1px solid var(--border)" }}
        onClick={() => setExpanded(e => !e)}
      >
        <div className="flex items-center gap-2">
          <span className="mono text-xs font-bold" style={{ color: meta.color }}>{meta.label.toUpperCase()}</span>
          <span className="mono text-xs px-1.5 py-0.5 rounded" style={{ background: "var(--surface-3)", color: "var(--text-muted)" }}>
            {cards.length}
          </span>
        </div>
        <span className="mono text-xs" style={{ color: "var(--text-dim)" }}>{expanded ? "▲" : "▼"}</span>
      </button>
      {expanded && (
        <div className="flex-1 overflow-y-auto p-2" style={{ maxHeight: 520 }}>
          {cards.length === 0
            ? <div className="mono text-xs text-center py-6" style={{ color: "var(--text-dim)" }}>—</div>
            : cards.map(c => <KanbanCardUI key={c.client_id} card={c} compact={compact} showRole onOpen={onOpen} />)
          }
        </div>
      )}
    </div>
  );
}

// ─── Executive Kanban View ────────────────────────────────────────────────────

function ExecKanbanView() {
  const router = useRouter();
  const [data, setData] = useState<ExecKanban | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    setLoading(true);
    fde.getExecKanban().then(setData).catch(e => setErr(e.message)).finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="flex items-center justify-center h-64"><Spinner size={8} /></div>;
  if (err) return <div className="p-8 mono text-xs" style={{ color: "var(--red)" }}>Error: {err}</div>;
  if (!data) return null;

  const { stats, columns } = data;

  return (
    <div className="p-8 space-y-6">
      <ViewHeader title="Firm Deliverables Board" sub="EXECUTIVE VIEW · ALL 150 CLIENTS · CLICK CARD FOR DETAILS" />

      <div className="grid grid-cols-5 gap-3">
        <StatCard label="TOTAL CLIENTS" value={stats.total_clients} color="var(--text)" />
        <StatCard label="READY TO FILE" value={fmtPct(stats.filed_pct)} color="var(--emerald)" />
        <StatCard label="OVERDUE RISK" value={stats.overdue_count} color="var(--red)" />
        <StatCard label="FEE AT RISK" value={fmt$(stats.fee_at_risk)} color="var(--amber)" />
        <StatCard label="AWAITING DOCS" value={stats.by_column.awaiting_docs} color="var(--blue)" />
      </div>

      {/* Pipeline bar */}
      <div className="card p-4">
        <div className="mono text-xs mb-2" style={{ color: "var(--text-dim)" }}>PIPELINE DISTRIBUTION</div>
        <div className="flex h-5 rounded overflow-hidden gap-0.5">
          {COLUMN_ORDER.map(k => {
            const w = ((columns[k]?.length ?? 0) / stats.total_clients * 100).toFixed(1);
            return (
              <div key={k} style={{ width: w + "%", background: COLUMN_META[k].color, opacity: 0.7, minWidth: w === "0.0" ? 0 : 2 }}
                title={`${COLUMN_META[k].label}: ${columns[k]?.length ?? 0}`} />
            );
          })}
        </div>
        <div className="flex gap-4 mt-2 flex-wrap">
          {COLUMN_ORDER.map(k => (
            <div key={k} className="flex items-center gap-1.5">
              <div className="w-2 h-2 rounded-full" style={{ background: COLUMN_META[k].color }} />
              <span className="mono text-xs" style={{ color: "var(--text-muted)" }}>{COLUMN_META[k].label} ({columns[k]?.length ?? 0})</span>
            </div>
          ))}
        </div>
      </div>

      <div className="grid gap-3" style={{ gridTemplateColumns: "repeat(5, minmax(200px, 1fr))" }}>
        {COLUMN_ORDER.map(k => (
          <KanbanColumn key={k} colKey={k} cards={columns[k] ?? []} compact onOpen={id => router.push(`/client/${id}`)} />
        ))}
      </div>
    </div>
  );
}

// ─── Exec Staff Roster + Drill ────────────────────────────────────────────────

function ExecStaffRosterView() {
  const router = useRouter();
  const [roster, setRoster] = useState<StaffMember[]>([]);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<StaffMember | null>(null);
  const [workload, setWorkload] = useState<StaffWorkload | null>(null);
  const [wlLoading, setWlLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    fde.getStaffRoster().then(setRoster).finally(() => setLoading(false));
  }, []);

  const drillInto = useCallback((s: StaffMember) => {
    setSelected(s); setWorkload(null); setWlLoading(true);
    fde.getStaffWorkload(s.staff_id).then(setWorkload).finally(() => setWlLoading(false));
  }, []);

  const rc = (r: string) => r === "HIGH" ? "var(--red)" : r === "MEDIUM" ? "var(--amber)" : "var(--emerald)";
  const rb = (r: string) => r === "HIGH" ? "rgba(232,64,96,0.12)" : r === "MEDIUM" ? "rgba(232,151,10,0.12)" : "rgba(14,184,118,0.12)";

  if (loading) return <div className="flex items-center justify-center h-64"><Spinner size={8} /></div>;

  return (
    <div className="p-8 space-y-6">
      <ViewHeader
        title="Staff Operations Board"
        sub="EXECUTIVE VIEW · TEAM CAPACITY · CLICK ROW TO DRILL IN"
        action={selected && (
          <button onClick={() => { setSelected(null); setWorkload(null); }} className="btn btn-ghost text-xs">← All Staff</button>
        )}
      />

      {!selected ? (
        <>
          <div className="grid grid-cols-4 gap-3">
            <StatCard label="TOTAL STAFF" value={roster.length} color="var(--text)" />
            <StatCard label="HIGH BURNOUT" value={roster.filter(s => s.burnout_risk === "HIGH").length} color="var(--red)" />
            <StatCard label="AVG UTILIZATION" value={fmtPct(roster.length ? roster.reduce((a, s) => a + s.utilization_pct, 0) / roster.length : 0)} color="var(--amber)" />
            <StatCard label="CHASING HRS" value={fmtH(roster.reduce((a, s) => a + s.ytd_chasing_hours, 0))} color="var(--red)" sub="firm-wide YTD" />
          </div>
          <div className="card overflow-hidden">
            <div className="px-5 py-3" style={{ borderBottom: "1px solid var(--border)" }}>
              <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>TEAM — CLICK TO DRILL INTO WORK BOARD</div>
            </div>
            <table className="data-table">
              <thead>
                <tr><th>Name</th><th>Role</th><th>Clients</th><th>YTD Hrs</th><th>Chasing</th><th>Utilization</th><th>Burnout</th><th></th></tr>
              </thead>
              <tbody>
                {roster.map(s => (
                  <tr key={s.staff_id} style={{ cursor: "pointer" }} onClick={() => drillInto(s)}>
                    <td>
                      <div className="font-medium text-sm" style={{ color: "var(--text)" }}>{s.name}</div>
                      <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>{s.staff_id}</div>
                    </td>
                    <td><span className="text-xs" style={{ color: "var(--text-muted)" }}>{s.role}</span></td>
                    <td><span className="mono text-xs">{s.client_count}</span></td>
                    <td><span className="mono text-xs">{fmtH(s.ytd_hours)}</span></td>
                    <td><span className="mono text-xs" style={{ color: s.ytd_chasing_hours > 10 ? "var(--amber)" : "var(--text-muted)" }}>{fmtH(s.ytd_chasing_hours)}</span></td>
                    <td>
                      <div className="flex items-center gap-2">
                        <div className="progress-bar" style={{ minWidth: 60 }}>
                          <div className="progress-fill" style={{ width: `${Math.min(s.utilization_pct, 100)}%`, background: rc(s.burnout_risk) }} />
                        </div>
                        <span className="mono text-xs" style={{ color: rc(s.burnout_risk) }}>{fmtPct(s.utilization_pct)}</span>
                      </div>
                    </td>
                    <td><span className="badge" style={{ background: rb(s.burnout_risk), color: rc(s.burnout_risk) }}>{s.burnout_risk}</span></td>
                    <td><button className="btn btn-ghost text-xs px-2 py-1" onClick={e => { e.stopPropagation(); drillInto(s); }}>View →</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <>
          <div className="flex items-center gap-4 card p-4">
            <div>
              <div className="font-bold text-lg" style={{ color: "var(--text)" }}>{selected.name}</div>
              <div className="mono text-xs mt-0.5" style={{ color: "var(--text-dim)" }}>
                {selected.role} · {selected.specialty} · {selected.client_count} clients
              </div>
            </div>
            <div className="flex gap-4 ml-auto">
              {[
                { label: "utilization", val: fmtPct(selected.utilization_pct), color: rc(selected.burnout_risk) },
                { label: "chasing hrs", val: fmtH(selected.ytd_chasing_hours), color: "var(--amber)" },
                { label: "clients", val: String(workload?.total_clients ?? "—"), color: "var(--text)" },
              ].map(s => (
                <div key={s.label} className="text-center">
                  <div className="display font-bold text-xl" style={{ color: s.color }}>{s.val}</div>
                  <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>{s.label}</div>
                </div>
              ))}
            </div>
          </div>
          {wlLoading
            ? <div className="flex items-center justify-center h-48"><Spinner size={8} /></div>
            : workload && (
              <div className="grid gap-3" style={{ gridTemplateColumns: "repeat(5, minmax(200px, 1fr))" }}>
                {COLUMN_ORDER.map(k => (
                  <KanbanColumn key={k} colKey={k} cards={(workload.columns as any)[k] ?? []} onOpen={id => router.push(`/client/${id}`)} />
                ))}
              </div>
            )
          }
        </>
      )}
    </div>
  );
}

// ─── Legislative Radar ────────────────────────────────────────────────────────

const COMPLEXITY_COLOR: Record<string, string> = {
  low: "var(--emerald)",
  medium: "var(--amber)",
  high: "var(--red)",
};

// ── Filter chip strip ─────────────────────────────────────────────────────────
function FilterChips<T extends string>({
  label,
  options,
  value,
  onChange,
  activeColor = "var(--blue)",
}: {
  label: string;
  options: { value: T; label: string }[];
  value: T;
  onChange: (v: T) => void;
  activeColor?: string;
}) {
  return (
    <div className="flex items-center gap-2 flex-wrap">
      <span className="mono text-xs shrink-0" style={{ color: "var(--text-dim)" }}>{label}</span>
      {options.map(o => (
        <button key={o.value} onClick={() => onChange(o.value)}
          className="mono text-xs px-3 py-1 rounded-full transition-all"
          style={{
            background: value === o.value ? activeColor : "var(--surface-2)",
            color: value === o.value ? "#fff" : "var(--text-dim)",
            border: "1px solid " + (value === o.value ? activeColor : "var(--border)"),
          }}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

// ── Cache status bar ─────────────────────────────────────────────────────────
function CacheStatusBar({ data, onRefresh, loading }: {
  data: LegislativeScanResult;
  onRefresh: () => void;
  loading: boolean;
}) {
  const cachedAt = data._cached_at_ts ? new Date(data._cached_at_ts * 1000) : null;
  const expiresIn = cachedAt
    ? Math.max(0, Math.round((cachedAt.getTime() + 6 * 3600 * 1000 - Date.now()) / 60000))
    : null;
  return (
    <div className="flex items-center justify-between px-4 py-2 rounded-lg"
      style={{ background: "var(--surface-2)", border: "1px solid var(--border)" }}>
      <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>
        {data.from_cache
          ? `📋 Cached · saved ${cachedAt?.toLocaleTimeString() ?? ""} · expires in ~${expiresIn}m`
          : `🔄 Fresh scan · ${new Date(data.fetched_at).toLocaleTimeString()}`}
      </div>
      <button onClick={onRefresh} disabled={loading}
        className="btn btn-ghost mono text-xs flex items-center gap-1">
        {loading ? <><Spinner size={3} />Refreshing…</> : "↻ Refresh"}
      </button>
    </div>
  );
}

// ── Rule card ─────────────────────────────────────────────────────────────────
function LegislativeRuleCard({
  rule,
  expanded,
  onToggle,
  assignments,
  onAssign,
  openClient,
  activeStateFilter,
}: {
  rule: LegislativeRule;
  expanded: boolean;
  onToggle: () => void;
  assignments: Record<string, boolean>;
  onAssign: (key: string) => void;
  openClient: (id: string) => void;
  activeStateFilter: string;
}) {
  const complexColor = COMPLEXITY_COLOR[rule.complexity] ?? "var(--text-dim)";
  const isState = (rule.affects_states ?? []).length > 0;

  // Apply state filter to the client list shown in the expanded table
  const displayedClients = activeStateFilter === "ALL"
    ? rule.affected_clients
    : rule.affected_clients.filter(c => c.state === activeStateFilter);

  const displayCount = displayedClients.length;
  const displayAdvisory = displayedClients.reduce((s, c) => s + c.advisory_opportunity, 0);

  return (
    <div className="card" style={{ overflow: "hidden" }}>
      {/* Clickable header */}
      <button
        onClick={onToggle}
        className="w-full text-left p-4 flex items-start gap-3 hover:opacity-90 transition-opacity"
        style={{ background: "none", border: "none" }}
      >
        <div className="mt-1.5 shrink-0 w-2.5 h-2.5 rounded-full" style={{ background: complexColor }} />

        <div className="flex-1 min-w-0">
          {/* Title + scope badges */}
          <div className="flex items-start gap-2 flex-wrap mb-1">
            <span className="font-semibold text-sm" style={{ color: "var(--text)" }}>{rule.title}</span>
            {isState
              ? (rule.affects_states ?? []).map(s => (
                  <span key={s} className="badge badge-amber" style={{ fontSize: "0.6rem", flexShrink: 0 }}>{s}</span>
                ))
              : <span className="mono text-xs px-1.5 py-0.5 rounded shrink-0"
                  style={{ background: "var(--surface-2)", color: "var(--text-dim)" }}>federal</span>
            }
          </div>
          {/* Source line */}
          <div className="mono text-xs mb-1" style={{ color: "var(--text-dim)" }}>
            {rule.source} · {rule.date}
          </div>
          {/* Summary */}
          <div className="text-xs leading-relaxed line-clamp-2" style={{ color: "var(--text-muted)" }}>
            {rule.summary}
          </div>
        </div>

        {/* Right column stats */}
        <div className="shrink-0 text-right ml-4 space-y-0.5">
          <div className="mono text-xs font-bold" style={{ color: "var(--emerald)" }}>
            {fmt$(displayAdvisory)}
          </div>
          <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>
            {displayCount} client{displayCount !== 1 ? "s" : ""}
            {activeStateFilter !== "ALL" && (
              <span style={{ color: "var(--blue)" }}> · {activeStateFilter}</span>
            )}
          </div>
          <div className="mono text-xs" style={{ color: complexColor }}>
            {rule.complexity} · {rule.advisory_hours_estimate}h
          </div>
          <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>
            {expanded ? "▲ hide" : "▼ clients"}
          </div>
        </div>
      </button>

      {/* Expanded: affected clients table */}
      {expanded && (
        <div style={{ borderTop: "1px solid var(--border)" }}>
          <div className="px-4 py-2 mono text-xs flex items-center gap-3"
            style={{ background: "var(--surface-2)", color: "var(--text-dim)" }}>
            <span>AFFECTED CLIENTS</span>
            {activeStateFilter !== "ALL" && (
              <span className="badge badge-blue" style={{ fontSize: "0.6rem" }}>
                filtered to {activeStateFilter} · {displayCount} shown
              </span>
            )}
            <span className="ml-auto">{fmt$(displayAdvisory)} total opportunity</span>
          </div>

          {displayedClients.length === 0 ? (
            <div className="px-4 py-4 mono text-xs" style={{ color: "var(--text-dim)" }}>
              No clients in {activeStateFilter} matched this rule.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--border)" }}>
                    {["Client", "State", "Form", "Industry", "Rate/h", "Hrs", "Est. Fee", ""].map(h => (
                      <th key={h} className="text-left px-3 py-2 mono"
                        style={{ color: "var(--text-dim)", whiteSpace: "nowrap", fontWeight: 500 }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {displayedClients.slice(0, 25).map(c => {
                    const key = `${rule.update_id}:${c.client_id}`;
                    const assigned = assignments[key] ?? false;
                    return (
                      <tr key={c.client_id}
                        style={{ borderBottom: "1px solid var(--border)" }}
                        className="hover:bg-surface-2 transition-colors">
                        <td className="px-3 py-2" style={{ color: "var(--text)" }}>
                          <button onClick={() => openClient(c.client_id)}
                            className="hover:underline text-left font-medium">
                            {c.name}
                          </button>
                        </td>
                        <td className="px-3 py-2 mono" style={{ color: "var(--text-dim)" }}>
                          <span className="badge badge-amber" style={{ fontSize: "0.6rem" }}>{c.state}</span>
                        </td>
                        <td className="px-3 py-2 mono" style={{ color: "var(--text-muted)" }}>{c.primary_form}</td>
                        <td className="px-3 py-2 mono" style={{
                          color: "var(--text-dim)", maxWidth: 130,
                          overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap"
                        }}>{c.industry}</td>
                        <td className="px-3 py-2 mono" style={{ color: "var(--text-muted)" }}>{fmt$(c.billing_rate)}</td>
                        <td className="px-3 py-2 mono" style={{ color: "var(--text-dim)" }}>{c.advisory_hours}h</td>
                        <td className="px-3 py-2 mono font-bold" style={{ color: "var(--emerald)" }}>
                          {fmt$(c.advisory_opportunity)}
                        </td>
                        <td className="px-3 py-2">
                          <button
                            onClick={() => onAssign(key)}
                            className={`btn text-xs ${assigned ? "btn-emerald" : "btn-primary"}`}
                            style={{ padding: "2px 10px", fontSize: "0.65rem" }}>
                            {assigned ? "✓ Assigned" : "Assign"}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                  {displayedClients.length > 25 && (
                    <tr>
                      <td colSpan={8} className="px-3 py-2 mono text-xs"
                        style={{ color: "var(--text-dim)" }}>
                        +{displayedClients.length - 25} more clients not shown
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Summary stats bar ────────────────────────────────────────────────────────
function LegislativeStatsBar({ data, filteredClients, filteredAdvisory, filteredRules }: {
  data: LegislativeScanResult;
  filteredClients: number;
  filteredAdvisory: number;
  filteredRules: number;
}) {
  return (
    <div className="grid grid-cols-4 gap-3">
      <StatCard label="RULES MATCHED" value={`${filteredRules} / ${data.total_rules}`} color="var(--text)" />
      <StatCard label="CLIENTS FLAGGED" value={filteredClients} color="var(--amber)" />
      <StatCard label="ADVISORY POTENTIAL" value={fmt$(filteredAdvisory)} color="var(--emerald)" />
      <StatCard label="AVG / CLIENT" value={fmt$(filteredClients > 0 ? Math.round(filteredAdvisory / filteredClients) : 0)} color="var(--text-dim)" />
    </div>
  );
}

// ── Main view ────────────────────────────────────────────────────────────────
function BOIRadarView({ openClient }: { openClient: (id: string) => void }) {
  const [data, setData] = useState<LegislativeScanResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedIds, setExpandedIds] = useState<Set<string>>(new Set());
  const [assignments, setAssignments] = useState<Record<string, boolean>>({});
  const [stateFilter, setStateFilter] = useState<string>("ALL");
  const [scopeFilter, setScopeFilter] = useState<"all" | "federal" | "state">("all");
  const [complexFilter, setComplexFilter] = useState<"all" | "low" | "medium" | "high">("all");

  const doScan = async (refresh = false) => {
    setLoading(true); setError(null); setExpandedIds(new Set());
    try { setData(await fde.getLegislativeScan(refresh)); }
    catch (e: any) { setError(e?.message ?? "Scan failed"); }
    finally { setLoading(false); }
  };

  useEffect(() => { doScan(false); }, []);

  const toggleExpand = (id: string) =>
    setExpandedIds(prev => { const n = new Set(prev); n.has(id) ? n.delete(id) : n.add(id); return n; });

  const toggleAssign = (key: string) =>
    setAssignments(prev => ({ ...prev, [key]: !prev[key] }));

  // Unique states derived from all matched clients
  const allStates = data
    ? Array.from(new Set(
        data.rules.flatMap(r => r.affected_clients.map(c => c.state)).filter(Boolean)
      )).sort()
    : [];

  // Apply all three filters to rules list
  const visibleRules = (data?.rules ?? []).filter(r => {
    // State filter: show rule if at least one client in the selected state is affected
    const stateOk = stateFilter === "ALL" || r.affected_clients.some(c => c.state === stateFilter);
    // Scope filter: "state" rules are those with affects_states populated
    const scopeOk = scopeFilter === "all"
      || (scopeFilter === "federal" && (r.affects_states ?? []).length === 0)
      || (scopeFilter === "state" && (r.affects_states ?? []).length > 0);
    // Complexity filter
    const compOk = complexFilter === "all" || r.complexity === complexFilter;
    return stateOk && scopeOk && compOk;
  });

  // Compute filtered totals (respecting state filter in client counts too)
  const filteredAdvisory = visibleRules.reduce((s, r) => {
    const clients = stateFilter === "ALL" ? r.affected_clients : r.affected_clients.filter(c => c.state === stateFilter);
    return s + clients.reduce((cs, c) => cs + c.advisory_opportunity, 0);
  }, 0);
  const filteredClientIds = new Set(visibleRules.flatMap(r =>
    (stateFilter === "ALL" ? r.affected_clients : r.affected_clients.filter(c => c.state === stateFilter))
      .map(c => c.client_id)
  ));

  return (
    <div className="p-8 space-y-6 max-w-5xl">

      {/* ── Header ── */}
      <ViewHeader
        title="Legislative Radar"
        sub="LIVE IRS FEED · STATE REVENUE DEPTS · CLIENT IMPACT · ADVISORY MARGIN"
        action={
          (!data && !loading) ? (
            <button onClick={() => doScan(false)}
              className="btn btn-primary flex items-center gap-2">
              Run Scan
            </button>
          ) : null
        }
      />

      {/* ── Loading state ── */}
      {loading && (
        <div className="card p-10 flex flex-col items-center gap-4">
          <Spinner size={10} />
          <div className="space-y-1 text-center">
            <div className="mono text-sm" style={{ color: "var(--text)" }}>Fetching IRS RSS + state revenue pages…</div>
            <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>
              Enriching rules with Haiku · Matching clients · ~20–40s
            </div>
          </div>
        </div>
      )}

      {/* ── Error ── */}
      {error && (
        <div className="card p-4 mono text-xs" style={{ color: "var(--red)", borderColor: "var(--red)" }}>{error}</div>
      )}

      {/* ── Results ── */}
      {data && !loading && (
        <div className="space-y-5">

          {/* Cache status + refresh */}
          <CacheStatusBar data={data} onRefresh={() => doScan(true)} loading={loading} />

          {/* Summary stats */}
          <LegislativeStatsBar
            data={data}
            filteredRules={visibleRules.length}
            filteredClients={filteredClientIds.size}
            filteredAdvisory={filteredAdvisory}
          />

          {/* ── Filter panel ── */}
          <div className="card p-4 space-y-3">
            <div className="mono text-xs mb-1" style={{ color: "var(--text-dim)" }}>FILTERS</div>

            <FilterChips
              label="SCOPE"
              value={scopeFilter}
              onChange={setScopeFilter}
              activeColor="var(--amber)"
              options={[
                { value: "all", label: "ALL" },
                { value: "federal", label: "FEDERAL" },
                { value: "state", label: "STATE" },
              ]}
            />

            <FilterChips
              label="COMPLEXITY"
              value={complexFilter}
              onChange={setComplexFilter}
              activeColor="var(--text)"
              options={[
                { value: "all", label: "ALL" },
                { value: "low", label: "● LOW" },
                { value: "medium", label: "● MED" },
                { value: "high", label: "● HIGH" },
              ]}
            />

            {allStates.length > 0 && (
              <FilterChips
                label="CLIENT STATE"
                value={stateFilter as any}
                onChange={(v) => setStateFilter(v)}
                activeColor="var(--blue)"
                options={[
                  { value: "ALL", label: "ALL STATES" },
                  ...allStates.map(s => ({ value: s, label: s })),
                ]}
              />
            )}
          </div>

          {/* ── Rule cards ── */}
          <div className="space-y-2">
            <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>
              {visibleRules.length} RULE{visibleRules.length !== 1 ? "S" : ""} SHOWN
              {stateFilter !== "ALL" && ` · CLIENT TABLE FILTERED TO ${stateFilter}`}
              {" · CLICK RULE TO EXPAND AFFECTED CLIENTS"}
            </div>
            {visibleRules.length === 0 && (
              <EmptyState msg="No rules match the current filters." />
            )}
            {visibleRules.map(rule => (
              <LegislativeRuleCard
                key={rule.update_id}
                rule={rule}
                expanded={expandedIds.has(rule.update_id)}
                onToggle={() => toggleExpand(rule.update_id)}
                assignments={assignments}
                onAssign={toggleAssign}
                openClient={openClient}
                activeStateFilter={stateFilter}
              />
            ))}
          </div>
        </div>
      )}

      {/* ── Empty ── */}
      {!data && !loading && !error && (
        <EmptyState msg="Run the scan to fetch live IRS + state legislative changes and match them to your clients." />
      )}
    </div>
  );
}

// ─── Exec Analytics ───────────────────────────────────────────────────────────

function ExecAnalyticsView({
  marginData, setMarginData,
}: {
  marginData: MarginReport | null; setMarginData: (v: MarginReport | null) => void;
}) {
  const [loading, setLoading] = useState(false);
  const [fromCache, setFromCache] = useState<boolean | null>(null);
  const [cachedAt, setCachedAt] = useState<string | null>(null);

  const load = async (refresh = false) => {
    setLoading(true);
    try {
      const r = await fde.getMarginFirm(refresh);
      setMarginData(r);
      setFromCache((r as any).from_cache ?? false);
      setCachedAt((r as any).cached_at ?? null);
    } finally { setLoading(false); }
  };

  useEffect(() => { load(false); }, []);

  const firm = marginData?.firm_summary;

  return (
    <div className="p-8 space-y-6 max-w-5xl">
      <ViewHeader
        title="Exec Analytics"
        sub="DOC-CHASING P&L · MARGIN GUARD · AUTO-DAILY CACHE"
        action={
          <div className="flex items-center gap-3">
            {fromCache !== null && (
              <span className="mono text-xs" style={{ color: "var(--text-dim)" }}>
                {fromCache ? `📋 Cached ${cachedAt?.slice(0, 10) ?? ""}` : "🔄 Fresh"}
              </span>
            )}
            <button onClick={() => load(true)} disabled={loading} className="btn btn-ghost flex items-center gap-2">
              {loading ? <><Spinner />Refreshing…</> : "Refresh Now"}
            </button>
          </div>
        }
      />

      {!firm && loading && <div className="flex items-center justify-center h-48"><Spinner size={8} /></div>}

      {firm && marginData && (() => {
        const all = marginData.all_clients ?? [];
        const hourlyRate = firm.total_chasing_cost / (firm.total_chasing_hours || 1);
        const realizationGapHours = all.reduce((s, c) => s + (c.realization_gap_hours ?? 0), 0);
        const realizationGapCost = realizationGapHours * hourlyRate;
        const totalWastedHours = firm.total_chasing_hours + realizationGapHours;

        // Per-staff aggregate from all_clients
        const staffMap: Record<string, { name: string; clients: number; chasing: number; cost: number; productive: number; gap: number }> = {};
        for (const c of all) {
          const k = c.preparer || "Unassigned";
          if (!staffMap[k]) staffMap[k] = { name: k, clients: 0, chasing: 0, cost: 0, productive: 0, gap: 0 };
          staffMap[k].clients++;
          staffMap[k].chasing += c.chasing_hours;
          staffMap[k].cost += c.chasing_cost;
          staffMap[k].productive += c.productive_hours;
          staffMap[k].gap += c.realization_gap_hours ?? 0;
        }
        const staffRows = Object.values(staffMap)
          .sort((a, b) => b.cost - a.cost)
          .slice(0, 15);

        const avgChasingPct = firm.total_chasing_hours / (firm.total_productive_hours + firm.total_chasing_hours) * 100;
        const industryBenchmark = 8; // % industry benchmark for doc-chasing
        const excessPct = Math.max(0, avgChasingPct - industryBenchmark);
        const savingsAtBenchmark = (excessPct / 100) * (firm.total_productive_hours + firm.total_chasing_hours) * hourlyRate;

        return (
          <>
            {/* Hero KPIs */}
            <div className="grid grid-cols-4 gap-3">
              <StatCard label="CHASING COST (YTD)" value={fmt$(firm.total_chasing_cost)} color="var(--red)" sub="direct labour cost" />
              <StatCard label="REALIZATION GAP" value={fmt$(realizationGapCost)} color="var(--amber)" sub="over-budget hours" />
              <StatCard label="TOTAL RECOVERABLE" value={fmt$(firm.estimated_recoverable_revenue)} color="var(--emerald)" sub="if workflows fixed" />
              <StatCard label="EFFECTIVE RATE LOSS" value={fmtPct(firm.chasing_cost_as_pct_of_fees)} color="var(--red)" sub="of total fees burned" />
            </div>

            {/* Hours + savings opportunity */}
            <div className="grid grid-cols-2 gap-4">
              <div className="card p-5">
                <SectionLabel>Hours Breakdown</SectionLabel>
                {[
                  { label: "Productive (billed)", val: firm.total_productive_hours, color: "var(--emerald)" },
                  { label: "Doc Chasing (waste)", val: firm.total_chasing_hours, color: "var(--red)" },
                  { label: "Realization Gap", val: realizationGapHours, color: "var(--amber)" },
                ].map(row => {
                  const total = firm.total_productive_hours + firm.total_chasing_hours + realizationGapHours;
                  return (
                    <div key={row.label} className="mb-3">
                      <div className="flex justify-between mb-1">
                        <span className="mono text-xs" style={{ color: "var(--text-muted)" }}>{row.label}</span>
                        <span className="mono text-xs" style={{ color: row.color }}>{fmtH(row.val)}</span>
                      </div>
                      <div className="progress-bar">
                        <div className="progress-fill" style={{ width: `${(row.val / total * 100).toFixed(1)}%`, background: row.color }} />
                      </div>
                    </div>
                  );
                })}
                <div className="mt-3 pt-3" style={{ borderTop: "1px solid var(--border)" }}>
                  <div className="flex justify-between">
                    <span className="mono text-xs" style={{ color: "var(--text-dim)" }}>Total wasted hours (chasing + gap)</span>
                    <span className="mono text-xs font-bold" style={{ color: "var(--red)" }}>{fmtH(totalWastedHours)}</span>
                  </div>
                  <div className="flex justify-between mt-1">
                    <span className="mono text-xs" style={{ color: "var(--text-dim)" }}>Blended cost / hour</span>
                    <span className="mono text-xs" style={{ color: "var(--amber)" }}>{fmt$(hourlyRate)}/hr</span>
                  </div>
                </div>
              </div>

              <div className="card p-5">
                <SectionLabel>Savings Opportunity</SectionLabel>
                <div className="space-y-3">
                  {[
                    { label: "Current chasing % of total hours", val: fmtPct(avgChasingPct), color: "var(--red)" },
                    { label: "Industry benchmark (doc-chasing)", val: fmtPct(industryBenchmark), color: "var(--emerald)" },
                    { label: "Excess above benchmark", val: fmtPct(excessPct), color: "var(--amber)" },
                    { label: "Savings if at benchmark", val: fmt$(savingsAtBenchmark), color: "var(--emerald)" },
                  ].map(r => (
                    <div key={r.label} className="flex justify-between items-center">
                      <span className="text-xs" style={{ color: "var(--text-muted)" }}>{r.label}</span>
                      <span className="mono text-sm font-bold" style={{ color: r.color }}>{r.val}</span>
                    </div>
                  ))}
                  <div className="mt-3 pt-3 card-2 p-3" style={{ borderTop: "1px solid var(--border)" }}>
                    <div className="mono text-xs mb-1" style={{ color: "var(--text-dim)" }}>ROI PROJECTION</div>
                    <div className="text-sm" style={{ color: "var(--text-muted)" }}>
                      Eliminating excess doc-chasing would free <strong style={{ color: "var(--amber)" }}>{fmtH(excessPct / 100 * (firm.total_productive_hours + firm.total_chasing_hours))}</strong> of staff time, 
                      worth <strong style={{ color: "var(--emerald)" }}>{fmt$(savingsAtBenchmark)}/yr</strong> in recovered capacity.
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Per-staff efficiency table */}
            <div>
              <SectionLabel>Staff Efficiency Breakdown</SectionLabel>
              <div className="card overflow-hidden">
                <table className="data-table">
                  <thead>
                    <tr><th>Preparer</th><th>Clients</th><th>Productive Hrs</th><th>Chasing Hrs</th><th>Chasing Cost</th><th>Realization Gap</th><th>Chasing %</th></tr>
                  </thead>
                  <tbody>
                    {staffRows.map(s => {
                      const pct = s.chasing / (s.productive + s.chasing) * 100;
                      return (
                        <tr key={s.name}>
                          <td><span className="text-sm font-medium" style={{ color: "var(--text)" }}>{s.name}</span></td>
                          <td><span className="mono text-xs">{s.clients}</span></td>
                          <td><span className="mono text-xs" style={{ color: "var(--emerald)" }}>{fmtH(s.productive)}</span></td>
                          <td><span className="mono text-xs" style={{ color: "var(--red)" }}>{fmtH(s.chasing)}</span></td>
                          <td><span className="mono text-xs" style={{ color: "var(--red)" }}>{fmt$(s.cost)}</span></td>
                          <td><span className="mono text-xs" style={{ color: "var(--amber)" }}>{fmtH(s.gap)}</span></td>
                          <td>
                            <div className="flex items-center gap-2">
                              <div className="progress-bar" style={{ minWidth: 50 }}>
                                <div className="progress-fill" style={{ width: `${Math.min(pct, 100).toFixed(1)}%`, background: pct > 20 ? "var(--red)" : pct > 10 ? "var(--amber)" : "var(--emerald)" }} />
                              </div>
                              <span className="mono text-xs" style={{ color: pct > 20 ? "var(--red)" : pct > 10 ? "var(--amber)" : "var(--emerald)" }}>{fmtPct(pct)}</span>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            {/* High-risk clients */}
            {marginData.high_risk_clients?.length > 0 && (
              <div>
                <SectionLabel>High Risk Clients — Margin Under Threat</SectionLabel>
                <div className="card overflow-hidden">
                  <table className="data-table">
                    <thead>
                      <tr><th>Client</th><th>Preparer</th><th>Chasing %</th><th>Chasing Cost</th><th>Realization Gap</th><th>Net Margin</th><th>Risk</th></tr>
                    </thead>
                    <tbody>
                      {marginData.high_risk_clients.slice(0, 20).map(c => (
                        <tr key={c.client_id}>
                          <td>
                            <div className="text-sm" style={{ color: "var(--text)" }}>{c.client_name}</div>
                            <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>{c.client_id}</div>
                          </td>
                          <td><span className="mono text-xs">{c.preparer}</span></td>
                          <td><span className="mono text-xs" style={{ color: "var(--amber)" }}>{fmtPct(c.chasing_pct_of_total)}</span></td>
                          <td><span className="mono text-xs" style={{ color: "var(--red)" }}>{fmt$(c.chasing_cost)}</span></td>
                          <td><span className="mono text-xs" style={{ color: "var(--amber)" }}>{fmtH(c.realization_gap_hours ?? 0)}</span></td>
                          <td><span className="mono text-xs" style={{ color: c.net_margin_after_chasing > 0 ? "var(--emerald)" : "var(--red)" }}>{fmt$(c.net_margin_after_chasing)}</span></td>
                          <td><span className={`badge badge-${c.margin_at_risk === "HIGH" ? "red" : "amber"}`}>{c.margin_at_risk}</span></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </>
        );
      })()}
    </div>
  );
}

// ─── AI Intelligence (exec — per-client, cached) ──────────────────────────────

function AIView({
  clientId, setClientId,
  intelligence, setIntelligence,
}: {
  clientId: string; setClientId: (v: string) => void;
  intelligence: ClientIntelligence | null; setIntelligence: (v: ClientIntelligence | null) => void;
}) {
  const router = useRouter();
  const [loading, setLoading] = useState(false);
  const [notFound, setNotFound] = useState(false);

  // Cached list
  const [cachedList, setCachedList] = useState<IntelligenceSummary[]>([]);
  const [listLoading, setListLoading] = useState(false);
  const [query, setQuery] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setListLoading(true);
    fde.listClientIntelligence().then(setCachedList).finally(() => setListLoading(false));
  }, []);

  const filtered = query.trim().length > 0
    ? cachedList.filter(c =>
        c.client_id.toLowerCase().includes(query.toLowerCase()) ||
        c.name.toLowerCase().includes(query.toLowerCase())
      )
    : cachedList;

  const load = async (cid: string, refresh = false) => {
    if (!cid) return;
    setLoading(true); setNotFound(false); setIntelligence(null);
    try {
      const r = await fde.getClientIntelligence(cid, refresh);
      setIntelligence(r);
      setClientId(cid);
    } catch (e: any) {
      if (e.message?.includes("404") || e.message?.includes("not found")) setNotFound(true);
    } finally { setLoading(false); }
  };

  const riskColor = (s: number) => s > 70 ? "var(--red)" : s > 40 ? "var(--amber)" : "var(--emerald)";

  return (
    <div className="p-8 space-y-6 max-w-5xl">
      <ViewHeader title="AI Intelligence" sub="CLIENT INTELLIGENCE · CACHED PER CLIENT · RE-ANALYZE ON DEMAND" />

      <div className="grid grid-cols-2 gap-5">
        {/* Left: cached list with search */}
        <div className="card p-4 flex flex-col" style={{ maxHeight: "70vh" }}>
          <div className="flex items-center justify-between mb-3 shrink-0">
            <div className="mono text-xs font-semibold" style={{ color: "var(--text-dim)" }}>
              CACHED ANALYSES
              {!listLoading && <span className="ml-1 font-normal">({cachedList.length})</span>}
            </div>
            {listLoading && <Spinner size={3} />}
          </div>
          <input
            ref={inputRef}
            className="field mb-3 shrink-0"
            placeholder="Search by name or ID…"
            value={query}
            onChange={e => setQuery(e.target.value)}
          />
          <div className="flex-1 overflow-y-auto space-y-1 pr-1" style={{ scrollbarWidth: "thin" }}>
            {filtered.length === 0 && !listLoading && (
              <div className="mono text-xs py-4 text-center" style={{ color: "var(--text-dim)" }}>
                {query ? "No match — type a valid client ID to load fresh" : "No cached analyses yet"}
              </div>
            )}
            {filtered.map(c => {
              const active = clientId === c.client_id && intelligence !== null;
              return (
                <button
                  key={c.client_id}
                  onClick={() => load(c.client_id, false)}
                  className="w-full text-left px-3 py-2.5 rounded-lg transition-all"
                  style={{
                    background: active ? "var(--amber-soft)" : "var(--surface-2)",
                    border: `1px solid ${active ? "var(--amber)" : "var(--border)"}`,
                  }}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <div className="text-sm font-medium truncate" style={{ color: active ? "var(--amber)" : "var(--text)", maxWidth: 200 }}>{c.name}</div>
                      <div className="mono text-xs mt-0.5" style={{ color: "var(--text-dim)" }}>
                        {c.client_id} · {c.generated_at?.slice(0, 10)}
                        {c.red_flag_count > 0 && <span style={{ color: "var(--red)" }}> · {c.red_flag_count} flags</span>}
                      </div>
                    </div>
                    <div className="shrink-0 text-right">
                      <div className="display font-bold text-lg" style={{ color: riskColor(c.flight_risk_score) }}>{c.flight_risk_score}</div>
                      <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>risk</div>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
          {/* Manual ID entry for non-cached clients */}
          <div className="mt-3 pt-3 shrink-0" style={{ borderTop: "1px solid var(--border)" }}>
            <div className="mono text-xs mb-2" style={{ color: "var(--text-dim)" }}>LOAD BY ID (any client)</div>
            <div className="flex gap-2">
              <input
                className="field flex-1 text-xs"
                placeholder="e.g. C0050"
                value={clientId}
                onChange={e => { setClientId(e.target.value.toUpperCase()); setNotFound(false); setIntelligence(null); }}
                onKeyDown={e => { if (e.key === "Enter") load(clientId, false); }}
              />
              <button onClick={() => load(clientId, false)} disabled={!clientId || loading} className="btn btn-ghost text-xs">
                Load
              </button>
              <button onClick={() => load(clientId, true)} disabled={!clientId || loading} className="btn btn-primary text-xs">
                Analyze
              </button>
            </div>
            {notFound && (
              <div className="mono text-xs mt-2" style={{ color: "var(--red)" }}>
                ✕ Client not found: {clientId}
              </div>
            )}
          </div>
        </div>

        {/* Right: detail panel */}
        <div className="space-y-4">
          {loading && <div className="flex items-center justify-center h-48"><Spinner size={10} /></div>}

          {!loading && !intelligence && !notFound && (
            <div className="card p-6 h-48 flex items-center justify-center">
              <div className="mono text-xs text-center" style={{ color: "var(--text-dim)" }}>
                Select a client from the list<br />or enter an ID to load intelligence
              </div>
            </div>
          )}

          {!loading && notFound && (
            <div className="card p-6 flex items-center justify-center h-48">
              <div className="text-center">
                <div className="display font-bold text-xl mb-2" style={{ color: "var(--red)" }}>Client Not Found</div>
                <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>{clientId}</div>
              </div>
            </div>
          )}

          {intelligence && !loading && (
            <div className="space-y-4">
              <div className="card p-5 flex items-center gap-5">
                <div className="text-center shrink-0">
                  <div className="display font-bold text-5xl" style={{ color: riskColor(intelligence.flight_risk_score) }}>
                    {intelligence.flight_risk_score}
                  </div>
                  <div className="mono text-xs mt-1" style={{ color: "var(--text-dim)" }}>/ 100 FLIGHT RISK</div>
                </div>
                <div className="flex-1">
                  <div className="progress-bar mb-2">
                    <div className="progress-fill" style={{ width: `${intelligence.flight_risk_score}%`, background: riskColor(intelligence.flight_risk_score) }} />
                  </div>
                  <p className="text-sm" style={{ color: "var(--text-muted)" }}>{intelligence.flight_risk_rationale}</p>
                </div>
                <div className="shrink-0 flex flex-col items-end gap-2">
                  {intelligence.cached && (
                    <span className="mono text-xs" style={{ color: "var(--text-dim)" }}>📋 {intelligence.generated_at?.slice(0, 10)}</span>
                  )}
                  <button onClick={() => load(clientId, true)} disabled={loading} className="btn btn-ghost text-xs">Re-analyze</button>
                  <button onClick={() => router.push(`/client/${clientId}`)} className="btn btn-primary text-xs">Full Ticket →</button>
                </div>
              </div>

              {intelligence.red_flags?.length > 0 && (
                <div className="card p-4">
                  <div className="mono text-xs mb-2 font-semibold" style={{ color: "var(--red)" }}>⚠ RED FLAGS</div>
                  <div className="space-y-1.5">
                    {intelligence.red_flags.map((f, i) => (
                      <div key={i} className="card-2 p-2.5 text-xs" style={{ color: "var(--text-muted)" }}>{f}</div>
                    ))}
                  </div>
                </div>
              )}

              {intelligence.recommended_actions?.length > 0 && (
                <div className="card p-4">
                  <div className="mono text-xs mb-2" style={{ color: "var(--text-dim)" }}>RECOMMENDED ACTIONS</div>
                  <div className="space-y-1.5">
                    {intelligence.recommended_actions.map((a, i) => (
                      <div key={i} className="flex gap-2 items-start p-2.5 rounded-lg" style={{ background: "var(--surface-2)" }}>
                        <span className={`badge badge-${a.priority === "HIGH" ? "red" : a.priority === "MEDIUM" ? "amber" : "dim"} shrink-0 mt-0.5`}>{a.priority}</span>
                        <span className="text-xs" style={{ color: "var(--text-muted)" }}>{a.action}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {intelligence.recent_firm_changes?.length > 0 && (
                <div className="card p-4">
                  <div className="mono text-xs mb-2" style={{ color: "var(--text-dim)" }}>RECENT CHANGES</div>
                  <div className="space-y-1.5">
                    {intelligence.recent_firm_changes.map((c, i) => (
                      <div key={i} className="card-2 p-2.5 text-xs" style={{ color: "var(--text-muted)" }}>{c}</div>
                    ))}
                  </div>
                </div>
              )}

              <div className="card p-4">
                <div className="mono text-xs mb-1" style={{ color: "var(--text-dim)" }}>COMMUNICATION PREFERENCES</div>
                <p className="text-sm" style={{ color: "var(--text-muted)" }}>{intelligence.communication_preferences}</p>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ─── Staff: My Work Board ─────────────────────────────────────────────────────

function StaffKanbanView({ staffId, staffName, onSwitch }: { staffId: string; staffName: string; onSwitch: () => void }) {
  const router = useRouter();
  const [workload, setWorkload] = useState<StaffWorkload | null>(null);
  const [workloadLoading, setWorkloadLoading] = useState(false);

  useEffect(() => {
    setWorkload(null); setWorkloadLoading(true);
    fde.getStaffWorkload(staffId).then(setWorkload).finally(() => setWorkloadLoading(false));
  }, [staffId]);

  const rc = (r: string) => r === "HIGH" ? "var(--red)" : r === "MEDIUM" ? "var(--amber)" : "var(--emerald)";

  return (
    <div className="p-8 space-y-6">
      <ViewHeader
        title="My Work Board"
        sub={`STAFF VIEW · ${staffName.toUpperCase()} · CLICK CARD FOR DETAILS`}
        action={<button onClick={onSwitch} className="btn btn-ghost text-xs">Switch Staff ↩</button>}
      />

      <div className="grid grid-cols-3 gap-3">
        <StatCard label="CLIENTS ASSIGNED" value={workload?.total_clients ?? "—"} color="var(--text)" loading={workloadLoading} />
        <StatCard label="READY TO FILE" value={workload ? fmtPct(workload.ready_to_file_pct) : "—"} color="var(--emerald)" loading={workloadLoading} />
        <StatCard label="AWAITING DOCS" value={workload?.columns.awaiting_docs.length ?? "—"} color="var(--amber)" loading={workloadLoading} />
      </div>

      {workloadLoading && <div className="flex items-center justify-center h-48"><Spinner size={8} /></div>}

      {workload && (
        <div className="grid gap-3" style={{ gridTemplateColumns: "repeat(5, minmax(200px, 1fr))" }}>
          {COLUMN_ORDER.map(k => (
            <KanbanColumn key={k} colKey={k} cards={(workload.columns as any)[k] ?? []} onOpen={id => router.push(`/client/${id}`)} />
          ))}
        </div>
      )}
    </div>
  );
}

// ─── Staff: Reminders & Cron Config ──────────────────────────────────────────

function RemindersView({ staffId, staffName, onSwitch }: { staffId: string; staffName: string; onSwitch: () => void }) {
  const router = useRouter();

  // Staff's clients (flattened from workload)
  const [staffClients, setStaffClients] = useState<KanbanCard[]>([]);
  const [workloadLoading, setWorkloadLoading] = useState(false);

  // Selected client → suggestion + deps
  const [selectedClientId, setSelectedClientId] = useState("");
  const [suggestion, setSuggestion] = useState<FrequencySuggestion | null>(null);
  const [suggestLoading, setSuggestLoading] = useState(false);
  const [deps, setDeps] = useState<FdeDep[]>([]);
  const [depsLoading, setDepsLoading] = useState(false);

  // Cron config
  const [cronDays, setCronDays] = useState("");
  const [cronHour, setCronHour] = useState("9");
  const [cronLoading, setCronLoading] = useState(false);
  const [cronResult, setCronResult] = useState<string | null>(null);

  // Active reminders for selected client
  const [activeReminders, setActiveReminders] = useState<CronSchedule[]>([]);
  const [remindersLoading, setRemindersLoading] = useState(false);

  const loadReminders = (cid: string) => {
    setRemindersLoading(true);
    fde.getReminders(cid)
      .then(r => setActiveReminders((r.recurring ?? []).filter(s => s.active)))
      .finally(() => setRemindersLoading(false));
  };

  // Load staff clients on mount / staffId change
  useEffect(() => {
    setStaffClients([]); setSelectedClientId(""); setSuggestion(null); setDeps([]);
    setWorkloadLoading(true);
    fde.getStaffWorkload(staffId).then(wl => {
      const all = [
        ...wl.columns.awaiting_docs,
        ...wl.columns.docs_partial,
        ...wl.columns.in_prep,
        ...wl.columns.ready_to_file,
        ...wl.columns.overdue_risk,
      ];
      setStaffClients(all);
    }).finally(() => setWorkloadLoading(false));
  }, [staffId]);

  // When client changes → load suggestion + ALL pending deps + active reminders
  useEffect(() => {
    if (!selectedClientId) return;
    setSuggestion(null); setDeps([]); setCronDays(""); setCronResult(null); setActiveReminders([]);
    setSuggestLoading(true);
    fde.suggestFrequency(selectedClientId)
      .then(s => { setSuggestion(s); setCronDays(String(s.suggested_frequency_days)); })
      .finally(() => setSuggestLoading(false));
    setDepsLoading(true);
    fde.getDeps(selectedClientId, 2025)
      .then(d => setDeps(d.filter(x => x.status === "pending")))
      .finally(() => setDepsLoading(false));
    loadReminders(selectedClientId);
  }, [selectedClientId]);

  // Set cron for ALL pending deps at once
  const setCronAll = async () => {
    if (!cronDays || deps.length === 0) return;
    setCronLoading(true); setCronResult(null);
    try {
      await Promise.all(deps.map(d => fde.setFrequency(d.dep_id, parseInt(cronDays))));
      setCronResult(`✓ Cron set for ${deps.length} pending document${deps.length > 1 ? "s" : ""}: every ${cronDays} days at ${cronHour}:00`);
      loadReminders(selectedClientId);
    } catch (e: any) {
      setCronResult("Error: " + e.message);
    } finally { setCronLoading(false); }
  };

  const selectedCard = staffClients.find(c => c.client_id === selectedClientId);

  return (
    <div className="p-8 space-y-6 max-w-4xl">
      <ViewHeader
        title="Reminders & Follow-ups"
        sub={`AI CADENCE · ${staffName.toUpperCase()} · PER-CLIENT FREQUENCY`}
        action={<button onClick={onSwitch} className="btn btn-ghost text-xs">Switch Staff ↩</button>}
      />

      {/* Client picker */}
      <div className="card p-5">
        <div className="flex items-center justify-between mb-3">
          <SectionLabel>
            {staffName}'s Clients
            {!workloadLoading && staffClients.length > 0 && (
              <span className="ml-2 font-normal" style={{ color: "var(--text-dim)" }}>— {staffClients.length} total</span>
            )}
          </SectionLabel>
        </div>
        {workloadLoading
          ? <div className="flex items-center gap-3 py-4"><Spinner size={5} /><span className="mono text-xs" style={{ color: "var(--text-dim)" }}>Loading clients…</span></div>
          : staffClients.length === 0
            ? <EmptyState msg="No clients assigned." />
            : (
              <div className="grid grid-cols-2 gap-2 max-h-64 overflow-y-auto pr-1" style={{ scrollbarWidth: "thin" }}>
                {staffClients.map(c => {
                  const active = c.client_id === selectedClientId;
                  const colColor = c.column === "overdue_risk" ? "var(--red)" : c.column === "ready_to_file" ? "var(--emerald)" : c.column === "in_prep" ? "var(--blue)" : "var(--amber)";
                  return (
                    <button key={c.client_id} onClick={() => setSelectedClientId(c.client_id)}
                      className="card-2 p-3 text-left transition-all w-full"
                      style={{ border: `1px solid ${active ? "var(--amber)" : "var(--border)"}`, background: active ? "var(--amber-soft)" : "var(--surface-2)" }}
                    >
                      <div className="flex items-center justify-between mb-1">
                        <div className="text-sm font-medium truncate" style={{ color: active ? "var(--amber)" : "var(--text)", maxWidth: 160 }}>{c.name}</div>
                        <span className="mono text-xs shrink-0" style={{ color: "var(--text-dim)" }}>{c.primary_form}</span>
                      </div>
                      <div className="mono text-xs flex items-center gap-2" style={{ color: "var(--text-dim)" }}>
                        <span>{c.client_id}</span>
                        <span style={{ color: colColor }}>· {c.column.replace(/_/g, " ")}</span>
                        <span>· PBC {fmtPct(c.pbc_completion_pct)}</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            )
        }
      </div>

      {/* AI Suggestion */}
      {selectedClientId && (
        <>
          {suggestLoading
            ? <div className="flex items-center gap-3 card p-5"><Spinner size={5} /><span className="mono text-xs" style={{ color: "var(--text-dim)" }}>Analyzing email patterns…</span></div>
            : suggestion && (
              <div className="card p-5 space-y-4">
                <div className="flex items-start justify-between">
                  <div>
                    <div className="mono text-xs mb-1" style={{ color: "var(--text-dim)" }}>
                      AI FREQUENCY SUGGESTION · {selectedCard?.name ?? selectedClientId}
                    </div>
                    <div className="display font-bold text-3xl" style={{ color: "var(--amber)" }}>{suggestion.cadence_label}</div>
                  </div>
                  <div className="text-right space-y-1">
                    <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>
                      Responsiveness: <span style={{ color: "var(--text)" }}>{fmtPct(suggestion.responsiveness_ratio * 100)}</span>
                    </div>
                    <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>
                      {suggestion.inbound_emails} in / {suggestion.outbound_emails} out
                    </div>
                    {suggestion.flight_risk_score > 0 && (
                      <div className="mono text-xs" style={{ color: suggestion.flight_risk_score >= 70 ? "var(--red)" : "var(--text-dim)" }}>
                        Flight risk: {suggestion.flight_risk_score}/100
                      </div>
                    )}
                  </div>
                </div>
                <div className="card-2 p-3 text-sm" style={{ color: "var(--text-muted)" }}>{suggestion.rationale}</div>
                <button onClick={() => router.push(`/client/${selectedClientId}`)} className="btn btn-ghost text-xs">
                  Open Full Ticket →
                </button>
              </div>
            )
          }

          {/* Cron config — applies to ALL pending docs */}
          {(depsLoading || deps.length > 0) && (
            <div className="card p-5 space-y-4">
              <SectionLabel>Set Recurring Reminder for All Pending Documents</SectionLabel>
              {depsLoading
                ? <div className="flex items-center gap-3"><Spinner size={4} /><span className="mono text-xs" style={{ color: "var(--text-dim)" }}>Loading pending documents…</span></div>
                : deps.length === 0
                  ? <div className="mono text-xs" style={{ color: "var(--emerald)" }}>✓ No pending documents — all received.</div>
                  : (
                    <>
                      <div className="space-y-1.5 mb-2">
                        <div className="mono text-xs mb-2" style={{ color: "var(--text-dim)" }}>PENDING DOCUMENTS ({deps.length})</div>
                        {deps.map(d => (
                          <div key={d.dep_id} className="card-2 px-3 py-2 flex items-center justify-between">
                            <span className="text-xs" style={{ color: "var(--text-muted)" }}>{d.document_type}</span>
                            <span className={`badge badge-${d.status === "overdue" ? "red" : "amber"}`}>{d.status}</span>
                          </div>
                        ))}
                      </div>
                      <div className="grid grid-cols-2 gap-3">
                        <div>
                          <label className="mono text-xs block mb-1.5" style={{ color: "var(--text-dim)" }}>FREQUENCY (days)</label>
                          <input type="number" className="field" value={cronDays}
                            onChange={e => setCronDays(e.target.value)} min={1} max={30}
                            placeholder={suggestion ? String(suggestion.suggested_frequency_days) : "days"} />
                        </div>
                        <div>
                          <label className="mono text-xs block mb-1.5" style={{ color: "var(--text-dim)" }}>SEND HOUR (UTC)</label>
                          <input type="number" className="field" value={cronHour}
                            onChange={e => setCronHour(e.target.value)} min={0} max={23} />
                        </div>
                      </div>
                      <div className="flex items-center gap-3">
                        <button onClick={setCronAll} disabled={!cronDays || cronLoading} className="btn btn-primary flex items-center gap-2">
                          {cronLoading ? <><Spinner size={3} />Setting…</> : `Set Reminders for All ${deps.length} Documents`}
                        </button>
                        {cronResult && (
                          <span className="mono text-xs" style={{ color: cronResult.startsWith("✓") ? "var(--emerald)" : "var(--red)" }}>{cronResult}</span>
                        )}
                      </div>
                    </>
                  )
              }
            </div>
          )}

          {!depsLoading && deps.length === 0 && suggestion && (
            <EmptyState msg="All documents received — no pending items to set reminders for." />
          )}

          {/* Active reminders table */}
          <div className="card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <SectionLabel>Active Reminders Configured</SectionLabel>
              <button onClick={() => loadReminders(selectedClientId)} className="btn btn-ghost text-xs" disabled={remindersLoading}>↻ Refresh</button>
            </div>
            {remindersLoading
              ? <div className="flex items-center gap-3"><Spinner size={4} /><span className="mono text-xs" style={{ color: "var(--text-dim)" }}>Loading…</span></div>
              : activeReminders.length === 0
                ? <div className="mono text-xs py-2" style={{ color: "var(--text-dim)" }}>No active reminders configured for this client yet.</div>
                : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead>
                        <tr style={{ borderBottom: "1px solid var(--border)" }}>
                          {["Document", "Every", "Next Fire", "Last Fired", ""].map(h => (
                            <th key={h} className="text-left pb-2 pr-4 mono" style={{ color: "var(--text-dim)" }}>{h}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {activeReminders.map(r => (
                          <tr key={r.schedule_id} style={{ borderBottom: "1px solid var(--border-subtle, var(--border))" }}>
                            <td className="py-2 pr-4" style={{ color: "var(--text)" }}>{r.document_type}</td>
                            <td className="py-2 pr-4 mono" style={{ color: "var(--amber)" }}>{r.frequency_days}d</td>
                            <td className="py-2 pr-4 mono" style={{ color: "var(--text-muted)" }}>{r.next_fire_at ? new Date(r.next_fire_at).toLocaleDateString() : "—"}</td>
                            <td className="py-2 pr-4 mono" style={{ color: "var(--text-dim)" }}>{r.last_fired_at ? new Date(r.last_fired_at).toLocaleDateString() : "Never"}</td>
                            <td className="py-2">
                              <button
                                onClick={async () => { await fde.cancelCron(r.dep_id); loadReminders(selectedClientId); }}
                                className="mono text-xs" style={{ color: "var(--red)" }}
                              >Cancel</button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )
            }
          </div>
        </>
      )}

      {!selectedClientId && !workloadLoading && staffClients.length > 0 && (
        <EmptyState msg="Select a client above to load their AI-suggested email cadence." />
      )}
    </div>
  );
}

// ─── Dependencies View ────────────────────────────────────────────────────────

function DepsView({
  clientId, setClientId, taxYear, setTaxYear,
  deps, setDeps, reminders, setReminders,
  bootstrapResult, setBootstrapResult,
}: {
  clientId: string; setClientId: (v: string) => void;
  taxYear: number; setTaxYear: (v: number) => void;
  deps: FdeDep[]; setDeps: (d: FdeDep[]) => void;
  reminders: ClientReminders | null; setReminders: (r: ClientReminders | null) => void;
  bootstrapResult: BootstrapResult | null; setBootstrapResult: (r: BootstrapResult | null) => void;
}) {
  const [loading, setLoading] = useState(false);
  const [bootstrapping, setBootstrapping] = useState(false);
  const [receivedLoading, setReceivedLoading] = useState<Record<string, boolean>>({});
  const [freqInputs, setFreqInputs] = useState<Record<string, string>>({});
  const [freqLoading, setFreqLoading] = useState<Record<string, boolean>>({});

  const loadDeps = async (cid = clientId, yr = taxYear) => {
    if (!cid) return;
    setLoading(true);
    try {
      const [d, r] = await Promise.all([fde.getDeps(cid, yr), fde.getReminders(cid)]);
      setDeps(d); setReminders(r);
    } finally { setLoading(false); }
  };

  const doBootstrap = async () => {
    if (!clientId) return;
    setBootstrapping(true);
    try { const res = await fde.bootstrap(clientId, taxYear); setBootstrapResult(res); await loadDeps(); }
    finally { setBootstrapping(false); }
  };

  const markReceived = async (depId: string) => {
    setReceivedLoading(s => ({ ...s, [depId]: true }));
    try { await fde.markReceived(depId); setDeps(deps.map(d => d.dep_id === depId ? { ...d, status: "received" } : d)); }
    finally { setReceivedLoading(s => ({ ...s, [depId]: false })); }
  };

  const setFreq = async (depId: string) => {
    const days = parseInt(freqInputs[depId] ?? "");
    if (!days || days < 1) return;
    setFreqLoading(s => ({ ...s, [depId]: true }));
    try { await fde.setFrequency(depId, days); setDeps(deps.map(d => d.dep_id === depId ? { ...d, reminder_frequency_days: days } : d)); }
    finally { setFreqLoading(s => ({ ...s, [depId]: false })); }
  };

  const pending = deps.filter(d => d.status === "pending");
  const received = deps.filter(d => d.status === "received");

  return (
    <div className="p-8 space-y-6 max-w-5xl">
      <ViewHeader title="Client Dependencies" sub="TRACK · REMIND · EMAIL" />

      <div className="card p-5">
        <div className="flex flex-wrap gap-3 items-end">
          <div className="flex-1 min-w-40">
            <label className="mono text-xs block mb-1.5" style={{ color: "var(--text-dim)" }}>CLIENT ID</label>
            <input className="field" placeholder="e.g. C0001" value={clientId} onChange={e => setClientId(e.target.value.toUpperCase())} />
          </div>
          <div>
            <label className="mono text-xs block mb-1.5" style={{ color: "var(--text-dim)" }}>TAX YEAR</label>
            <input type="number" className="field w-24" value={taxYear} onChange={e => setTaxYear(parseInt(e.target.value))} min={2020} max={2026} />
          </div>
          <button onClick={() => loadDeps()} disabled={!clientId || loading} className="btn btn-ghost flex items-center gap-2">
            {loading ? <><Spinner />Loading…</> : "Load"}
          </button>
          <button onClick={doBootstrap} disabled={!clientId || bootstrapping} className="btn btn-primary flex items-center gap-2">
            {bootstrapping ? <><Spinner />Bootstrapping…</> : "Bootstrap Checklist"}
          </button>
        </div>
        {bootstrapResult && (
          <div className="mt-3 mono text-xs" style={{ color: "var(--emerald)" }}>
            ✓ Bootstrap: {bootstrapResult.created} created · {bootstrapResult.received_on_bootstrap} pre-marked received
          </div>
        )}
      </div>

      {deps.length > 0 && (
        <div className="grid grid-cols-3 gap-3">
          <StatCard label="PENDING" value={pending.length} color="var(--amber)" />
          <StatCard label="RECEIVED" value={received.length} color="var(--emerald)" />
          <StatCard label="TOTAL" value={deps.length} color="var(--text)" />
        </div>
      )}

      {deps.length > 0 && (
        <div className="card overflow-hidden">
          <table className="data-table">
            <thead>
              <tr><th>Document</th><th>Form</th><th>Status</th><th>Due</th><th>Freq (days)</th><th>Actions</th></tr>
            </thead>
            <tbody>
              {deps.map(dep => (
                <tr key={dep.dep_id}>
                  <td>
                    <div className="text-sm" style={{ color: "var(--text)" }}>{dep.document_type}</div>
                    <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>{dep.dep_id}</div>
                  </td>
                  <td><span className="mono text-xs">{dep.for_form}</span></td>
                  <td><span className={`badge badge-${dep.status === "received" ? "green" : dep.status === "overdue" ? "red" : "amber"}`}>{dep.status}</span></td>
                  <td><span className="mono text-xs">{dep.due_date ?? "—"}</span></td>
                  <td>
                    <div className="flex items-center gap-1">
                      <input
                        type="number"
                        className="field w-14 text-xs"
                        placeholder={dep.reminder_frequency_days?.toString() ?? "days"}
                        value={freqInputs[dep.dep_id] ?? ""}
                        onChange={e => setFreqInputs(s => ({ ...s, [dep.dep_id]: e.target.value }))}
                        min={1}
                      />
                      <button onClick={() => setFreq(dep.dep_id)} disabled={freqLoading[dep.dep_id]} className="btn btn-ghost text-xs px-1.5 py-1">
                        {freqLoading[dep.dep_id] ? <Spinner /> : "Set"}
                      </button>
                    </div>
                  </td>
                  <td>
                    {dep.status === "pending" && (
                      <button onClick={() => markReceived(dep.dep_id)} disabled={receivedLoading[dep.dep_id]} className="btn btn-emerald text-xs">
                        {receivedLoading[dep.dep_id] ? <Spinner /> : "Mark Received"}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {deps.length === 0 && !loading && clientId && (
        <EmptyState msg="No dependencies — click Load or Bootstrap Checklist." />
      )}
    </div>
  );
}

// ─── OcrView ──────────────────────────────────────────────────────────────────

const LOW_CONF = 90; // below this → highlight on PDF

function ConfBadge({ val }: { val: number }) {
  const color = val >= LOW_CONF ? "var(--green)" : val >= 70 ? "var(--amber)" : "#ef4444";
  return (
    <span className="mono text-xs px-1.5 py-0.5 rounded" style={{ background: "var(--surface-3)", color }}>
      {val > 0 ? `${val.toFixed(0)}%` : "—"}
    </span>
  );
}

function OcrRow({
  label, value, conf, regionKey, hoveredField, setHoveredField,
}: {
  label: string; value: string | number | null; conf?: number;
  regionKey?: string; hoveredField: string | null; setHoveredField: (k: string | null) => void;
}) {
  const isLow = conf !== undefined && conf > 0 && conf < LOW_CONF;
  const isHovered = hoveredField === regionKey;
  return (
    <div
      className="flex items-center gap-2 py-2 px-2 rounded transition-all cursor-default"
      style={{
        borderBottom: "1px solid var(--border)",
        background: isHovered ? "var(--surface-3)" : isLow ? "rgba(245,158,11,0.06)" : "transparent",
      }}
      onMouseEnter={() => regionKey && setHoveredField(regionKey)}
      onMouseLeave={() => setHoveredField(null)}
    >
      <span className="mono text-xs flex-1" style={{ color: isLow ? "var(--amber)" : "var(--text-muted)" }}>{label}</span>
      <span className="mono text-xs font-semibold" style={{ color: value != null ? "var(--text)" : "var(--text-dim)" }}>
        {value != null ? String(value) : "—"}
      </span>
      {conf !== undefined && <ConfBadge val={conf} />}
      {isLow && <span style={{ fontSize: 10, color: "var(--amber)" }}>⚠ verify</span>}
    </div>
  );
}

function PdfOverlay({
  imageB64, fieldRegions, fieldConfs, hoveredField, setHoveredField,
}: {
  imageB64: string;
  fieldRegions: Record<string, { x: number; y: number; w: number; h: number }>;
  fieldConfs: Record<string, number>;
  hoveredField: string | null;
  setHoveredField: (k: string | null) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [dims, setDims] = useState({ w: 0, h: 0 });

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const obs = new ResizeObserver(entries => {
      const e = entries[0];
      setDims({ w: e.contentRect.width, h: e.contentRect.height });
    });
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  return (
    <div ref={containerRef} style={{ position: "relative", lineHeight: 0 }}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={`data:image/jpeg;base64,${imageB64}`}
        alt="W-2 preview"
        style={{ width: "100%", display: "block", borderRadius: 8 }}
      />
      {dims.w > 0 && (
        <svg
          style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none" }}
          viewBox={`0 0 ${dims.w} ${dims.h}`}
          preserveAspectRatio="none"
        >
          {Object.entries(fieldRegions).map(([key, r]) => {
            const conf = fieldConfs[key] ?? 100;
            const isLow = conf > 0 && conf < LOW_CONF;
            const isHovered = hoveredField === key;
            if (!isLow && !isHovered) return null;
            const px = r.x * dims.w;
            const py = r.y * dims.h;
            const pw = r.w * dims.w;
            const ph = r.h * dims.h;
            const strokeColor = conf < 70 ? "#ef4444" : "#f59e0b";
            const fillColor = conf < 70 ? "rgba(239,68,68,0.15)" : "rgba(245,158,11,0.18)";
            return (
              <g key={key}>
                <rect
                  x={px} y={py} width={pw} height={ph}
                  fill={isHovered ? "rgba(245,158,11,0.28)" : fillColor}
                  stroke={strokeColor}
                  strokeWidth={isHovered ? 2.5 : 1.5}
                  rx={3}
                />
                <text
                  x={px + 3} y={py - 3}
                  fontSize={9} fill={strokeColor} fontFamily="monospace"
                >
                  {key.replace(/_/g, " ")} {conf.toFixed(0)}%
                </text>
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
}

function OcrView() {
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<W2OcrResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hoveredField, setHoveredField] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleParse = async () => {
    if (!file) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const r = await ocrW2(file);
      setResult(r);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const f = e.dataTransfer.files[0];
    if (f?.name.toLowerCase().endsWith(".pdf")) setFile(f);
  };

  const fc = result?._meta?.field_confidences ?? {};
  const fr = result?._meta?.field_regions ?? {};
  const fmtD = (n: number | null) => n != null ? `$${n.toLocaleString("en-US", { minimumFractionDigits: 2 })}` : null;

  const rowProps = (regionKey: string, conf: number) => ({
    regionKey, conf, hoveredField, setHoveredField,
  });

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* ── Top bar ── */}
      <div className="shrink-0 px-6 py-4 flex items-center gap-4" style={{ borderBottom: "1px solid var(--border)", background: "var(--surface)" }}>
        <div className="flex-1">
          <div className="display font-bold text-lg" style={{ color: "var(--text)" }}>Document OCR</div>
          <div className="mono text-xs mt-0.5" style={{ color: "var(--text-dim)" }}>
            W-2 · Tesseract 5 · pixel OCR · no LLM
            {result && <> · <span style={{ color: "var(--amber)" }}>{result._meta.ocr_engine}</span> · avg conf <ConfBadge val={result._meta.confidence_avg} /></>}
          </div>
        </div>

        {/* Drop zone + button inline */}
        <div
          className="flex items-center gap-3 px-4 py-2.5 rounded-xl transition-all"
          style={{
            border: `2px dashed ${dragging ? "var(--amber)" : "var(--border)"}`,
            background: dragging ? "rgba(245,158,11,0.06)" : "var(--surface-3)",
            cursor: "pointer",
          }}
          onClick={() => inputRef.current?.click()}
          onDragOver={e => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
        >
          <input
            ref={inputRef}
            type="file"
            accept=".pdf"
            className="hidden"
            onChange={e => { const f = e.target.files?.[0]; if (f) setFile(f); }}
          />
          <span style={{ fontSize: 18 }}>📄</span>
          <div>
            <div className="mono text-xs font-semibold" style={{ color: file ? "var(--text)" : "var(--text-muted)" }}>
              {file ? file.name : "Drop W-2 PDF here"}
            </div>
            {file && <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>{(file.size / 1024).toFixed(1)} KB · click to change</div>}
            {!file && <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>or click to browse</div>}
          </div>
        </div>

        <button
          onClick={handleParse}
          disabled={!file || loading}
          style={{
            display: "flex", alignItems: "center", gap: 8,
            padding: "10px 22px", borderRadius: 10, border: "none", cursor: !file || loading ? "not-allowed" : "pointer",
            background: !file || loading ? "var(--surface-3)" : "var(--amber)",
            color: !file || loading ? "var(--text-dim)" : "#0a0c14",
            fontFamily: "var(--font-mono, monospace)", fontSize: 13, fontWeight: 700,
            letterSpacing: "0.04em", transition: "all 0.15s",
            boxShadow: !file || loading ? "none" : "0 0 20px rgba(245,158,11,0.35)",
          }}
        >
          {loading ? <><Spinner size={3} />&nbsp;Scanning…</> : <>▶ Run OCR</>}
        </button>
      </div>

      {error && (
        <div className="shrink-0 mx-6 mt-3 mono text-xs p-3 rounded-lg" style={{ background: "rgba(239,68,68,0.1)", color: "#ef4444", border: "1px solid rgba(239,68,68,0.3)" }}>
          ⚠ {error}
        </div>
      )}

      {/* ── Main content ── */}
      {!result && !loading && (
        <div className="flex-1 flex items-center justify-center">
          <div className="text-center space-y-2">
            <div style={{ fontSize: 48 }}>🗂</div>
            <div className="mono text-sm" style={{ color: "var(--text-muted)" }}>Upload a W-2 PDF and click Run OCR</div>
            <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>Low-confidence fields will be highlighted directly on the document</div>
          </div>
        </div>
      )}

      {loading && (
        <div className="flex-1 flex items-center justify-center gap-3">
          <Spinner size={5} />
          <span className="mono text-sm" style={{ color: "var(--text-muted)" }}>Running Tesseract OCR…</span>
        </div>
      )}

      {result && (
        <div className="flex-1 flex overflow-hidden">
          {/* ── Left: PDF preview with overlay ── */}
          <div className="overflow-y-auto p-4" style={{ width: "46%", borderRight: "1px solid var(--border)", background: "var(--bg)" }}>
            <div className="mono text-xs mb-2 flex items-center gap-2" style={{ color: "var(--text-dim)" }}>
              <span>Page {result._meta.page_parsed}</span>
              <span style={{ color: "var(--border)" }}>·</span>
              <span style={{ color: "var(--amber)" }}>Amber = low confidence</span>
              <span style={{ color: "var(--border)" }}>·</span>
              <span style={{ color: "#ef4444" }}>Red = very low</span>
            </div>
            <PdfOverlay
              imageB64={result._meta.page_image_b64}
              fieldRegions={fr}
              fieldConfs={fc}
              hoveredField={hoveredField}
              setHoveredField={setHoveredField}
            />
          </div>

          {/* ── Right: extracted fields ── */}
          <div className="flex-1 overflow-y-auto p-5 space-y-4">
            {/* Identity strip */}
            <div className="rounded-lg px-4 py-3 flex flex-wrap gap-x-6 gap-y-1" style={{ background: "var(--surface)", border: "1px solid var(--border)" }}>
              <span className="mono text-xs" style={{ color: "var(--text-muted)" }}>Form <strong style={{ color: "var(--amber)" }}>{result.form}</strong></span>
              <span className="mono text-xs" style={{ color: "var(--text-muted)" }}>Tax year <strong style={{ color: "var(--text)" }}>{result.tax_year ?? "—"}</strong></span>
              <span className="mono text-xs" style={{ color: "var(--text-muted)" }}>Control# <strong style={{ color: "var(--text)" }}>{result.control_number ?? "—"}</strong></span>
            </div>

            {/* Employer / Employee */}
            <div className="grid grid-cols-2 gap-3">
              {([
                { title: "Employer", data: result.employer, rk: "employer" },
                { title: "Employee", data: result.employee, rk: "employee" },
              ] as const).map(({ title, data, rk }) => (
                <div
                  key={title}
                  className="rounded-lg p-3 transition-all"
                  style={{
                    background: "var(--surface)", border: "1px solid var(--border)",
                    outline: hoveredField === rk ? "2px solid var(--amber)" : "none",
                  }}
                  onMouseEnter={() => setHoveredField(rk)}
                  onMouseLeave={() => setHoveredField(null)}
                >
                  <div className="mono text-xs font-bold mb-2" style={{ color: "var(--amber)" }}>{title}</div>
                  {(["name", "ein", "ssn", "address", "city", "state", "zip"] as const).map(k => {
                    const v = (data as Record<string, string | null>)[k];
                    if (v === undefined) return null;
                    return (
                      <div key={k} className="flex justify-between py-1" style={{ borderBottom: "1px solid var(--border)" }}>
                        <span className="mono text-xs" style={{ color: "var(--text-muted)" }}>{k}</span>
                        <span className="mono text-xs" style={{ color: v ? "var(--text)" : "var(--text-dim)" }}>{v ?? "—"}</span>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>

            {/* Wage boxes */}
            <div className="rounded-lg p-3" style={{ background: "var(--surface)", border: "1px solid var(--border)" }}>
              <div className="mono text-xs font-bold mb-2" style={{ color: "var(--amber)" }}>Wage & Tax</div>
              <OcrRow label="Box 1 — Wages, tips, other comp"         value={fmtD(result.box_1_wages_tips_other_comp)}        {...rowProps("box_1",  fc.box_1  ?? 0)} />
              <OcrRow label="Box 2 — Federal income tax withheld"     value={fmtD(result.box_2_federal_income_tax_withheld)}  {...rowProps("box_2",  fc.box_2  ?? 0)} />
              <OcrRow label="Box 3 — Social security wages"           value={fmtD(result.box_3_social_security_wages)}        {...rowProps("box_3",  fc.box_3  ?? 0)} />
              <OcrRow label="Box 4 — Social security tax withheld"    value={fmtD(result.box_4_social_security_tax_withheld)} {...rowProps("box_4",  fc.box_4  ?? 0)} />
              <OcrRow label="Box 5 — Medicare wages and tips"         value={fmtD(result.box_5_medicare_wages_tips)}          {...rowProps("box_5",  fc.box_5  ?? 0)} />
              <OcrRow label="Box 6 — Medicare tax withheld"           value={fmtD(result.box_6_medicare_tax_withheld)}        {...rowProps("box_6",  fc.box_6  ?? 0)} />
            </div>

            {/* State */}
            <div className="rounded-lg p-3" style={{ background: "var(--surface)", border: "1px solid var(--border)" }}>
              <div className="mono text-xs font-bold mb-2" style={{ color: "var(--amber)" }}>State</div>
              <OcrRow label="Box 15 — State"               value={result.box_15_state}            {...rowProps("box_15_state", 99)} />
              <OcrRow label="Box 15 — State employer ID"   value={result.box_15_state_employer_id} {...rowProps("ein",         fc.ein   ?? 0)} />
              <OcrRow label="Box 16 — State wages"         value={fmtD(result.box_16_state_wages)} {...rowProps("box_16",      fc.box_16 ?? 0)} />
              <OcrRow label="Box 17 — State income tax"    value={fmtD(result.box_17_state_income_tax)} {...rowProps("box_17", fc.box_17 ?? 0)} />
            </div>

            {/* Box 13 */}
            <div className="rounded-lg p-3" style={{ background: "var(--surface)", border: "1px solid var(--border)" }}>
              <div className="mono text-xs font-bold mb-2" style={{ color: "var(--amber)" }}>Box 13 — Checkboxes</div>
              {Object.entries(result.box_13).map(([k, v]) => (
                <div key={k} className="flex justify-between py-1.5" style={{ borderBottom: "1px solid var(--border)" }}>
                  <span className="mono text-xs" style={{ color: "var(--text-muted)" }}>{k.replace(/_/g, " ")}</span>
                  <span className="mono text-xs font-semibold" style={{ color: v ? "var(--green)" : "var(--text-dim)" }}>{v ? "✓ Yes" : "No"}</span>
                </div>
              ))}
            </div>

            {/* Box 12 & 14 */}
            {(result.box_12_codes.length > 0 || result.box_14_other.length > 0) && (
              <div className="rounded-lg p-3" style={{ background: "var(--surface)", border: "1px solid var(--border)" }}>
                <div className="mono text-xs font-bold mb-2" style={{ color: "var(--amber)" }}>Box 12 & 14</div>
                {result.box_12_codes.map((c, i) => (
                  <OcrRow key={i} label={`Box 12 ${c.code} — ${c.label}`} value={fmtD(c.amount)} hoveredField={hoveredField} setHoveredField={setHoveredField} />
                ))}
                {result.box_14_other.map((item, i) => (
                  <OcrRow key={i} label={`Box 14 — ${item.description}`} value={fmtD(item.amount)} hoveredField={hoveredField} setHoveredField={setHoveredField} />
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

// ─── Sidebar ──────────────────────────────────────────────────────────────────

const EXEC_NAV = [
  { id: "exec_kanban" as ExecView,    label: "Deliverables Board", sub: "All 150 clients · pipeline" },
  { id: "exec_analytics" as ExecView, label: "Exec Analytics",     sub: "P&L · margin · daily cache" },
  { id: "staff" as ExecView,          label: "Staff Board",         sub: "Team capacity · drill-down" },
  { id: "boi_radar" as ExecView,      label: "Legislative Radar",   sub: "Live IRS + state feed · client impact" },
  { id: "ai" as ExecView,             label: "AI Intelligence",     sub: "Client intel · cached"      },
];

const STAFF_NAV = [
  { id: "staff_kanban" as StaffView,  label: "My Work Board",       sub: "Personal kanban · click ticket" },
  { id: "reminders" as StaffView,     label: "Reminders & Cron",    sub: "AI cadence · follow-up config"  },
  { id: "ocr" as StaffView,           label: "Document OCR",        sub: "W-2 pixel OCR · Tesseract"      },
];

function Sidebar({
  perspective, setPerspective, view, setView, staffName, onSwitchStaff,
}: {
  perspective: Perspective; setPerspective: (p: Perspective) => void;
  view: AnyView; setView: (v: AnyView) => void;
  staffName: string | null; onSwitchStaff: () => void;
}) {
  const nav = perspective === "executive" ? EXEC_NAV : STAFF_NAV;
  return (
    <nav className="w-60 shrink-0 flex flex-col h-screen overflow-auto"
      style={{ background: "var(--surface)", borderRight: "1px solid var(--border)" }}
    >
      <div className="h-16 flex items-center px-5 shrink-0" style={{ borderBottom: "1px solid var(--border)" }}>
        <div>
          <div className="display font-bold text-lg" style={{ color: "var(--amber)", letterSpacing: "-0.02em" }}>Firm-Brain OS</div>
          <div className="mono text-xs mt-0.5" style={{ color: "var(--text-dim)" }}>Henderson & Associates</div>
        </div>
      </div>

      <div className="p-3 shrink-0" style={{ borderBottom: "1px solid var(--border)" }}>
        <div className="mono text-xs mb-2" style={{ color: "var(--text-dim)" }}>PERSPECTIVE</div>
        <div className="flex gap-1.5">
          {(["executive", "staff"] as Perspective[]).map(p => (
            <button
              key={p}
              onClick={() => { setPerspective(p); setView(p === "executive" ? "exec_kanban" : "staff_kanban"); }}
              className="flex-1 py-1.5 rounded text-xs font-medium transition-all"
              style={{ background: perspective === p ? "var(--amber)" : "var(--surface-3)", color: perspective === p ? "#060810" : "var(--text-muted)" }}
            >
              {p === "executive" ? "Executive" : "Staff"}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 p-3 space-y-0.5 pt-3">
        {nav.map(item => {
          const active = view === item.id;
          return (
            <button
              key={item.id}
              onClick={() => setView(item.id)}
              className="w-full text-left px-3 py-2.5 rounded-lg transition-all"
              style={{
                background: active ? "var(--amber-soft)" : "transparent",
                borderLeft: active ? "2px solid var(--amber)" : "2px solid transparent",
              }}
            >
              <div className="text-sm font-medium" style={{ color: active ? "var(--amber)" : "var(--text-muted)" }}>{item.label}</div>
              <div className="mono text-xs mt-0.5" style={{ color: "var(--text-dim)" }}>{item.sub}</div>
            </button>
          );
        })}
      </div>

      <div className="p-4 shrink-0" style={{ borderTop: "1px solid var(--border)" }}>
        {perspective === "staff" && staffName && (
          <div className="flex items-center justify-between mb-3 px-1 py-1.5 rounded-lg" style={{ background: "var(--amber-soft)" }}>
            <span className="mono text-xs font-medium truncate" style={{ color: "var(--amber)" }}>↪ {staffName}</span>
            <button onClick={onSwitchStaff} className="mono text-xs shrink-0 ml-2" style={{ color: "var(--text-dim)" }}>switch</button>
          </div>
        )}
        <div className="flex items-center gap-2 mb-2">
          <div className="live-dot" />
          <span className="mono text-xs" style={{ color: "var(--text-muted)" }}>API connected</span>
        </div>
        <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>TY 2025 · Busy Season</div>
      </div>
    </nav>
  );
}

// ─── Root App ─────────────────────────────────────────────────────────────────

function StaffPickerScreen({
  onPick,
}: { onPick: (s: StaffMember) => void }) {
  const [roster, setRoster] = useState<StaffMember[]>([]);
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    setLoading(true);
    fde.getStaffRoster().then(setRoster).finally(() => setLoading(false));
  }, []);
  const rc = (r: string) => r === "HIGH" ? "var(--red)" : r === "MEDIUM" ? "var(--amber)" : "var(--emerald)";
  return (
    <div className="p-8">
      <div className="w-full max-w-5xl mx-auto space-y-6">
        <div className="text-center pt-4 mb-8">
          <div className="display font-bold text-3xl mb-2" style={{ color: "var(--amber)" }}>Staff Portal</div>
          <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>SELECT YOUR PROFILE TO CONTINUE · {roster.length} staff</div>
        </div>
        {loading
          ? <div className="flex justify-center py-12"><Spinner size={10} /></div>
          : (
            <div className="grid grid-cols-3 gap-3 pb-8">
              {roster.map(s => (
                <button
                  key={s.staff_id}
                  onClick={() => onPick(s)}
                  className="card p-5 text-left transition-all hover:border-amber-400"
                  style={{ border: "1px solid var(--border)" }}
                >
                  <div className="font-semibold text-base mb-1" style={{ color: "var(--text)" }}>{s.name}</div>
                  <div className="mono text-xs mb-3" style={{ color: "var(--text-dim)" }}>{s.role} · {s.specialty}</div>
                  <div className="grid grid-cols-3 gap-2">
                    <div>
                      <div className="mono text-xs font-bold" style={{ color: "var(--text)" }}>{s.client_count}</div>
                      <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>clients</div>
                    </div>
                    <div>
                      <div className="mono text-xs font-bold" style={{ color: rc(s.burnout_risk) }}>{fmtPct(s.utilization_pct)}</div>
                      <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>utilization</div>
                    </div>
                    <div>
                      <div className="mono text-xs font-bold" style={{ color: "var(--amber)" }}>{fmtH(s.ytd_chasing_hours)}</div>
                      <div className="mono text-xs" style={{ color: "var(--text-dim)" }}>chasing</div>
                    </div>
                  </div>
                </button>
              ))}
            </div>
          )
        }
      </div>
    </div>
  );
}

export default function App() {
  const [perspective, setPerspective] = useState<Perspective>("executive");
  const [view, setView] = useState<AnyView>("exec_kanban");

  // Shared client state
  const [clientId, setClientId] = useState("");
  const [taxYear, setTaxYear] = useState(2025);

  // Staff identity (picked on first staff view load)
  const [selectedStaff, setSelectedStaff] = useState<StaffMember | null>(null);

  // Per-view cached data
  const [deps, setDeps] = useState<FdeDep[]>([]);
  const [reminders, setReminders] = useState<ClientReminders | null>(null);
  const [bootstrapResult, setBootstrapResult] = useState<BootstrapResult | null>(null);
  const [marginData, setMarginData] = useState<MarginReport | null>(null);
  const [intelligence, setIntelligence] = useState<ClientIntelligence | null>(null);

  const router = useRouter();

  const sharedDepsProps = { clientId, setClientId, taxYear, setTaxYear, deps, setDeps, reminders, setReminders, bootstrapResult, setBootstrapResult };

  // When switching to executive, keep selectedStaff so coming back is instant
  const switchPerspective = (p: Perspective) => {
    setPerspective(p);
    setView(p === "executive" ? "exec_kanban" : "staff_kanban");
  };

  const renderView = () => {
    // Staff views require a staff identity selected first
    if (perspective === "staff" && !selectedStaff) {
      return <StaffPickerScreen onPick={s => setSelectedStaff(s)} />;
    }
    switch (view) {
      case "exec_kanban":    return <ExecKanbanView />;
      case "exec_analytics": return <ExecAnalyticsView marginData={marginData} setMarginData={setMarginData} />;
      case "staff":          return <ExecStaffRosterView />;
      case "boi_radar":      return <BOIRadarView openClient={id => router.push(`/client/${id}`)} />;
      case "ai":             return <AIView clientId={clientId} setClientId={setClientId} intelligence={intelligence} setIntelligence={setIntelligence} />;
      case "ocr":            return <OcrView />;
      case "staff_kanban":   return <StaffKanbanView staffId={selectedStaff!.staff_id} staffName={selectedStaff!.name} onSwitch={() => setSelectedStaff(null)} />;
      case "reminders":      return <RemindersView staffId={selectedStaff!.staff_id} staffName={selectedStaff!.name} onSwitch={() => setSelectedStaff(null)} />;
      default:               return <ExecKanbanView />;
    }
  };

  return (
    <div className="flex h-screen overflow-hidden" style={{ background: "var(--bg)" }}>
      <Sidebar
        perspective={perspective}
        setPerspective={switchPerspective}
        view={view}
        setView={setView}
        staffName={selectedStaff?.name ?? null}
        onSwitchStaff={() => setSelectedStaff(null)}
      />
      <main className="flex-1 overflow-auto" style={{ position: "relative", zIndex: 1 }}>
        {renderView()}
      </main>
    </div>
  );
}
