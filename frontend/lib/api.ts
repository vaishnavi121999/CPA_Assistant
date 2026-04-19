/**
 * Typed API client. Uses session cookies + CSRF header for state-changing
 * requests. NEVER stores tokens in localStorage (XSS exposure).
 */

const BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

function getCookie(name: string): string | undefined {
  if (typeof document === "undefined") return undefined;
  return document.cookie
    .split("; ")
    .find((r) => r.startsWith(name + "="))
    ?.split("=")[1];
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { "content-type": "application/json" };
  if (method !== "GET" && method !== "HEAD") {
    const csrf = getCookie("csrftoken");
    if (csrf) headers["x-csrftoken"] = csrf;
  }
  const res = await fetch(`${BASE}/api${path}`, {
    method,
    headers,
    credentials: "include",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const msg = await res.text().catch(() => res.statusText);
    throw new Error(msg || `http ${res.status}`);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body),
  patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, body),
  del: <T>(path: string) => request<T>("DELETE", path),
};

export type Client = {
  id: string;
  slug: string;
  entity_type: "individual" | "business";
  filing_status: string;
  state: string;
  created_at: string;
};

export type DependencySuggestion = {
  kind: string;
  confidence: number;
  reason: string;
  priority: string;
};

export type SuggestDependenciesResponse = {
  client_id: string;
  tax_year: number;
  suggestions: DependencySuggestion[];
  created_dependency_ids: string[];
};

export type GenerateReportResponse = {
  draft_id: string;
  client_id: string;
  tax_year: number;
  template: string;
  status: string;
  content: string;
  content_length: number;
};

export type ExtractResponse = {
  id: string;
  status: string;
  field_count: number;
  ocr_empty: boolean;
};

export type Me = {
  id: string;
  email: string;
  firm_id: string | null;
  mfa_verified: boolean;
};

export type ExtractedField = {
  id: string;
  key: string;
  value_text: string;
  value_minor_units: number | null;
  currency: string;
  confidence: number;
  source_page: number | null;
  source_bbox: number[] | null;
  review_status: "pending" | "accepted" | "edited" | "rejected";
  edited_value_text: string;
};

export type Flag = {
  id: string;
  reason: string;
  severity: "info" | "warn" | "block";
  message: string;
  field_id: string | null;
  resolved: boolean;
};

export type Document = {
  id: string;
  client_id: string;
  tax_year: number;
  form_kind: string;
  storage_key: string;
  sha256: string;
  size_bytes: number;
  mime_type: string;
  status: string;
  uploaded_at: string;
  extracted_at?: string;
  fields: ExtractedField[];
  flags: Flag[];
};

export type UploadDocumentResponse = {
  id: string;
  status: string;
  sha256: string;
};

export type Dependency = {
  id: string;
  client: string;
  client_slug: string;
  kind: string;
  tax_year: number;
  status: "pending" | "requested" | "received" | "complete" | "cancelled";
  due_at?: string;
  notes?: string;
  created_at: string;
  updated_at: string;
  reminders: Reminder[];
  time_entries: TimeEntry[];
};

export type DependencyCreate = {
  client: string;
  kind: string;
  tax_year: number;
  status?: string;
  due_at?: string;
  notes?: string;
};

export type DependencyUpdate = {
  status?: string;
  due_at?: string;
  notes?: string;
};

export type Reminder = {
  id: string;
  dependency: string;
  kind: "one_shot" | "recurring";
  next_fire_at: string;
  cadence?: string;
  schedule?: string;
  schedule_details?: ReminderSchedule;
  sent_at?: string;
  idempotency_key: string;
  created_at: string;
};

export type ReminderSchedule = {
  id: string;
  name: string;
  cron_expression: string;
  timezone: string;
  quiet_hours_start?: string;
  quiet_hours_end?: string;
  skip_weekends: boolean;
  skip_holidays: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

export type ReminderScheduleCreate = {
  name: string;
  cron_expression: string;
  timezone?: string;
  quiet_hours_start?: string;
  quiet_hours_end?: string;
  skip_weekends?: boolean;
  skip_holidays?: boolean;
};

export type ReminderScheduleUpdate = Partial<ReminderScheduleCreate>;

export type TimeEntry = {
  id: string;
  dependency: string;
  accountant: string;
  accountant_name: string;
  activity: "reminder_sent" | "follow_up" | "document_received" | "review" | "other";
  started_at: string;
  ended_at?: string;
  duration_minutes?: number;
  notes?: string;
  created_at: string;
};

export type TimeEntryCreate = {
  dependency: string;
  activity?: string;
  notes?: string;
};

export type ReportDraft = {
  id: string;
  client: string;
  client_slug: string;
  template: string;
  content: string;
  status: "draft" | "finalized";
  created_at: string;
  updated_at: string;
  finalized_at?: string;
};

export type ReportDraftCreate = {
  client: string;
  template: string;
  content: string;
};

export type ReportVersion = {
  id: string;
  draft: string;
  draft_template: string;
  draft_client_slug: string;
  amendment_of: string | null;
  author: string;
  author_email: string;
  content_hash: string;
  content: string;
  generated_at: string;
};

export type SkillsDoc = {
  id: string;
  version: number;
  content: string;
  status: "active" | "proposed" | "rejected";
  proposed_by: string | null;
  proposed_by_email: string | null;
  approved_by: string | null;
  approved_by_email: string | null;
  approved_at: string | null;
  created_at: string;
};

export type SkillsDocCreate = {
  version: number;
  content: string;
};

// ── JSON cache layer types ──────────────────────────────────────────────────────

export type FdeDep = {
  dep_id: string;
  client_id: string;
  tax_year: number;
  for_form: string;
  document_type: string;
  status: "pending" | "received" | "overdue" | "waived";
  due_date: string | null;
  registered_at: string;
  updated_at: string;
  reminder_frequency_days: number | null;
  last_reminder_sent_at: string | null;
  notes: string | null;
};

export type BootstrapResult = {
  client_id: string;
  form: string;
  total_in_checklist: number;
  created: number;
  already_existed: number;
  pending_new: number;
  received_on_bootstrap: number;
};

export type FdeReminder = {
  reminder_id: string;
  client_id: string;
  dep_id: string;
  document_type: string;
  reminder_type: "one_time" | "recurring";
  channel: string;
  scheduled_for: string | null;
  status: "pending" | "sent" | "cancelled";
  created_at: string;
  sent_at: string | null;
};

export type CronSchedule = {
  schedule_id: string;
  client_id: string;
  dep_id: string;
  document_type: string;
  frequency_days: number;
  active: boolean;
  created_at: string;
  last_fired_at: string | null;
  next_fire_at: string;
};

export type ClientReminders = {
  client_id: string;
  one_time: FdeReminder[];
  recurring: CronSchedule[];
};

export type MarginClient = {
  client_id: string;
  client_name: string;
  entity_type: string;
  preparer: string;
  annual_fee: number;
  budget_hours_proxy: number;
  total_hours: number;
  productive_hours: number;
  chasing_hours: number;
  chasing_pct_of_total: number;
  chasing_cost: number;
  realization_gap_hours: number;
  net_margin_after_chasing: number;
  margin_at_risk: "HIGH" | "MEDIUM" | "LOW";
};

export type MarginReport = {
  firm_summary: {
    total_chasing_hours: number;
    total_chasing_cost: number;
    total_productive_hours: number;
    total_annual_fees: number;
    total_billed: number;
    clients_analyzed: number;
    chasing_cost_as_pct_of_fees: number;
    estimated_recoverable_revenue: number;
  };
  high_risk_clients: MarginClient[];
  all_clients: MarginClient[];
};

export type ClientIntelligence = {
  client_id: string;
  communication_preferences: string;
  recent_firm_changes: string[];
  red_flags: string[];
  flight_risk_score: number;
  flight_risk_rationale: string;
  key_relationships: string;
  recommended_actions: { priority: string; action: string }[];
  quirks_and_sensitivities: string;
  generated_at: string;
  cached: boolean;
};

export type FdeReport = {
  report_id: string;
  client_id: string;
  tax_year: number;
  generated_at: string;
  status: "pending_review" | "approved" | "rejected";
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_notes: string | null;
  content: {
    executive_summary: string;
    engagement_status: {
      pbc_narrative: string;
      readiness_to_prepare: "READY" | "PARTIAL" | "BLOCKED";
      blocking_items: string[];
    };
    client_relationship: {
      responsiveness_assessment: string;
      open_questions: string[];
    };
    margin_insight: {
      narrative: string;
      flag_for_partner: boolean;
    };
    recommended_actions: { priority: string; action: string }[];
    flags_for_review: string[];
  };
};

export type StaffMember = {
  staff_id: string;
  name: string;
  email: string;
  role: string;
  specialty: string;
  annual_hours_target: number;
  billable_rate: number;
  hire_date: string;
  ytd_hours: number;
  ytd_chasing_hours: number;
  utilization_pct: number;
  burnout_risk: "HIGH" | "MEDIUM" | "LOW";
  client_count: number;
};

export type KanbanCard = {
  client_id: string;
  name: string;
  entity_type: string;
  primary_form: string;
  annual_fee: number;
  deadline: string;
  original_deadline: string;
  on_extension: boolean;
  days_to_deadline: number;
  pbc_completion_pct: number;
  pbc_received: number;
  pbc_total: number;
  preparer_id: string;
  preparer?: string;
  column: string;
  actual_hours?: number;
  budgeted_hours?: number;
  realization_gap?: number | null;
  chasing_hours?: number;
  my_role?: string;
};

export type ClientDetail = KanbanCard & {
  ein: string;
  email: string;
  phone: string;
  primary_contact_name: string;
  primary_contact_title: string;
  industry: string;
  services: string[];
  annual_revenue: number;
  client_since: string;
  fye: string;
  state: string;
  city: string;
  preferred_comm: string;
  portal_access: boolean;
  engagement_billing_rate: number;
  budgeted_hours: number;
  ytd_revenue: number;
  ytd_expenses: number;
  preparer_name: string;
  manager_name: string;
  partner_name: string;
  dependencies: FdeDep[];
};

export type LegislativeClient = {
  client_id: string;
  name: string;
  state: string;
  entity_type: string;
  industry: string;
  primary_form: string;
  billing_rate: number;
  advisory_hours: number;
  advisory_opportunity: number;
};

export type LegislativeRule = {
  update_id: string;
  title: string;
  summary: string;
  source: string;
  date: string;
  url: string;
  affects_forms: string[];
  affects_industries: string[];
  affects_states: string[];
  complexity: "low" | "medium" | "high";
  advisory_hours_estimate: number;
  scope: "federal" | "state";
  state: string | null;
  affected_clients_count: number;
  rule_advisory_total: number;
  affected_clients: LegislativeClient[];
};

export type LegislativeScanResult = {
  fetched_at: string;
  total_rules: number;
  total_affected_clients: number;
  total_advisory_potential: number;
  rules: LegislativeRule[];
  from_cache?: boolean;
  _cached_at_ts?: number;
};

export type IntelligenceSummary = {
  client_id: string;
  name: string;
  flight_risk_score: number;
  generated_at: string;
  red_flag_count: number;
};

export type FrequencySuggestion = {
  client_id: string;
  suggested_frequency_days: number;
  cadence_label: string;
  rationale: string;
  responsiveness_ratio: number;
  inbound_emails: number;
  outbound_emails: number;
  flight_risk_score: number;
};

export type StaffWorkload = {
  staff_id: string;
  total_clients: number;
  ready_to_file_pct: number;
  columns: {
    awaiting_docs: KanbanCard[];
    docs_partial: KanbanCard[];
    in_prep: KanbanCard[];
    ready_to_file: KanbanCard[];
    overdue_risk: KanbanCard[];
  };
};

export type ExecKanban = {
  stats: {
    total_clients: number;
    fee_at_risk: number;
    filed_pct: number;
    overdue_count: number;
    by_column: Record<string, number>;
  };
  columns: {
    awaiting_docs: KanbanCard[];
    docs_partial: KanbanCard[];
    in_prep: KanbanCard[];
    ready_to_file: KanbanCard[];
    overdue_risk: KanbanCard[];
  };
};

// ── JSON cache layer endpoints ─────────────────────────────────────────────────

const FDE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

async function fdeRequest<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${FDE}${path}`, {
    method,
    headers: body ? { "content-type": "application/json" } : {},
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const msg = await res.text().catch(() => res.statusText);
    throw new Error(msg || `http ${res.status}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const fde = {
  // Dependencies
  bootstrap: (clientId: string, taxYear = 2024) =>
    fdeRequest<BootstrapResult>("POST", `/api/dependencies/bootstrap/${clientId}?tax_year=${taxYear}`),

  getDeps: (clientId: string, taxYear?: number) =>
    fdeRequest<FdeDep[]>("GET", `/api/dependencies/${clientId}${taxYear ? `?tax_year=${taxYear}` : ""}`),

  addDep: (clientId: string, body: { document_type: string; for_form: string; tax_year: number; due_date?: string; notes?: string }) =>
    fdeRequest<{ dep_id: string; status: string }>("POST", `/api/dependencies/${clientId}`, body),

  markReceived: (depId: string) =>
    fdeRequest<{ dep_id: string; status: string }>("PATCH", `/api/dependencies/${depId}/received`),

  setFrequency: (depId: string, frequencyDays: number) =>
    fdeRequest<{ dep_id: string; reminder_frequency_days: number }>("PATCH", `/api/dependencies/${depId}/reminder-frequency`, { frequency_days: frequencyDays }),

  firmPending: (taxYear = 2024) =>
    fdeRequest<FdeDep[]>("GET", `/api/dependencies/firm/pending?tax_year=${taxYear}`),

  // Reminders
  getReminders: (clientId: string) =>
    fdeRequest<ClientReminders>("GET", `/api/reminders/${clientId}`),

  cancelCron: (depId: string) =>
    fdeRequest<{ status: string }>("DELETE", `/api/reminders/cron/${depId}`),

  // Email
  sendSmartFollowup: (clientId: string) =>
    fdeRequest<{ draft: { email_subject: string; email_body: string; ai_reasoning: string }; send_result: { status: string } }>("POST", `/api/pbc-followup/${clientId}/send`),

  getAuditLog: (clientId: string) =>
    fdeRequest<{ client_id: string; recipient_domain: string; status: string; logged_at: string }[]>("GET", `/api/comms/audit/${clientId}`),

  // Margin (cached daily; refresh=true forces recompute)
  getMarginFirm: (refresh = false) =>
    fdeRequest<MarginReport & { from_cache: boolean; cached_at?: string }>("GET", `/api/executive/doc-chasing-margin${refresh ? "?refresh=true" : ""}`),

  getMarginClient: (clientId: string) =>
    fdeRequest<MarginClient>("GET", `/api/margin/client/${clientId}`),

  // Client Intelligence list (all cached summaries)
  listClientIntelligence: () =>
    fdeRequest<IntelligenceSummary[]>("GET", `/api/client-intelligence/list`),

  // Client Intelligence (unified ghost wiki + flight risk; cached)
  getClientIntelligence: (clientId: string, refresh = false) =>
    fdeRequest<ClientIntelligence>("GET", `/api/client-intelligence/${clientId}${refresh ? "?refresh=true" : ""}`),

  // Action items (cached report per client; generate on demand)
  getActionItems: (clientId: string) =>
    fdeRequest<{ client_id: string; status: string; generated_at: string | null; report: FdeReport["content"] | null }>("GET", `/api/action-items/${clientId}`),

  generateActionItems: (clientId: string, taxYear = 2025) =>
    fdeRequest<{ report_id: string; client_id: string; tax_year: number; status: string; generated_at: string }>("POST", `/api/action-items/${clientId}/generate?tax_year=${taxYear}`),

  // Reports
  generateReport: (clientId: string, taxYear = 2024) =>
    fdeRequest<{ report_id: string; client_id: string; tax_year: number; status: string; generated_at: string; report: FdeReport["content"] }>("POST", `/api/reports/generate/${clientId}?tax_year=${taxYear}`),

  listReports: (clientId: string) =>
    fdeRequest<FdeReport[]>("GET", `/api/reports/${clientId}`),

  approveReport: (reportId: string, reviewedBy: string, notes?: string) =>
    fdeRequest<{ report_id: string; status: string }>("PATCH", `/api/reports/${reportId}/approve`, { reviewed_by: reviewedBy, notes }),

  rejectReport: (reportId: string, reviewedBy: string, notes: string) =>
    fdeRequest<{ report_id: string; status: string }>("PATCH", `/api/reports/${reportId}/reject`, { reviewed_by: reviewedBy, notes }),

  // Clients
  listClients: () =>
    fdeRequest<(KanbanCard & { column: string })[]>("GET", `/api/clients`),

  getClientDetail: (clientId: string) =>
    fdeRequest<ClientDetail>("GET", `/api/clients/${clientId}`),

  // Staff operations
  getStaffRoster: () =>
    fdeRequest<StaffMember[]>("GET", `/api/staff/roster`),

  getStaffWorkload: (staffId: string) =>
    fdeRequest<StaffWorkload>("GET", `/api/staff/workload/${staffId}`),

  getExecKanban: () =>
    fdeRequest<ExecKanban>("GET", `/api/executive/kanban`),

  // Frequency suggestion
  suggestFrequency: (clientId: string) =>
    fdeRequest<FrequencySuggestion>("GET", `/api/reminders/suggest-frequency/${clientId}`),

  // BOI radar (exec only — legacy)
  getBOIRadar: () =>
    fdeRequest<{ impacted_clients: number; total_advisory_revenue_potential: number; forensic_agent_results: unknown[] }>("GET", `/api/legislative-radar/boi`),

  // Full Legislative Radar scan (IRS + state + client matching)
  getLegislativeScan: (refresh = false) =>
    fdeRequest<LegislativeScanResult>("GET", `/api/legislative-radar/scan${refresh ? "?refresh=true" : ""}`),

  // Legacy macro (BOI radar, etc.)
  getMacro: () =>
    fdeRequest<{ boi_radar: { impacted_clients: number; total_advisory_revenue_potential: number; forensic_agent_results: unknown[] }; advisory_insights: unknown[]; scope_creeps: unknown[]; burnout_risks: unknown[] }>("GET", `/api/executive/macro-firm-view`),

  getDispatch: (staffId: string) =>
    fdeRequest<{ client_id: string; name: string; entity_type: string; pbc_percent: number; action: string; priority_score: number }>("GET", `/api/dispatcher/${staffId}`),

  getPbcDraft: (clientId: string) =>
    fdeRequest<{ smart_draft: { email_subject: string; email_body: string; ai_reasoning: string } }>("GET", `/api/pbc-followup/${clientId}`),
};

export const clients = {
  list: () => api.get<Client[]>("/clients"),

  suggestDependencies: (
    clientId: string,
    taxYear: number,
    save = false
  ): Promise<SuggestDependenciesResponse> =>
    api.post<SuggestDependenciesResponse>(`/clients/${clientId}/suggest-dependencies`, {
      tax_year: taxYear,
      save,
    }),

  generateReport: (
    clientId: string,
    taxYear: number,
    template = "tax_summary"
  ): Promise<GenerateReportResponse> =>
    api.post<GenerateReportResponse>(`/clients/${clientId}/generate-report`, {
      tax_year: taxYear,
      template,
    }),
};

export const documents = {
  upload: (
    clientId: string,
    taxYear: number,
    formKind: string,
    file: File
  ): Promise<UploadDocumentResponse> => {
    const formData = new FormData();
    formData.append("client_id", clientId);
    formData.append("tax_year", taxYear.toString());
    formData.append("form_kind", formKind);
    formData.append("file", file);

    const csrf = getCookie("csrftoken");
    const headers: Record<string, string> = {};
    if (csrf) headers["x-csrftoken"] = csrf;

    return fetch(`${BASE}/api/documents/upload`, {
      method: "POST",
      headers,
      credentials: "include",
      body: formData,
    }).then(async (res) => {
      if (!res.ok) {
        const msg = await res.text().catch(() => res.statusText);
        throw new Error(msg || `http ${res.status}`);
      }
      return res.json() as Promise<UploadDocumentResponse>;
    });
  },

  get: (docId: string): Promise<Document> => api.get<Document>(`/documents/${docId}`),

  extract: (docId: string): Promise<ExtractResponse> =>
    api.post<ExtractResponse>(`/documents/${docId}/extract`),

  reviewField: (
    docId: string,
    fieldId: string,
    action: "accept" | "edit" | "reject",
    value?: string
  ): Promise<{ id: string; review_status: string }> =>
    api.post(`/documents/${docId}/fields/${fieldId}/review`, { action, value }),

  dependencies: {
    list: (clientId?: string) =>
      api.get<Dependency[]>(`/dependencies${clientId ? `?client_id=${clientId}` : ""}`),

    get: (id: string) => api.get<Dependency>(`/dependencies/${id}`),

    create: (data: DependencyCreate) => api.post<Dependency>(`/dependencies`, data),

    update: (id: string, data: DependencyUpdate) =>
      api.patch<Dependency>(`/dependencies/${id}`, data),

    sendEmail: (id: string) =>
      api.post<{ status: string; message_id?: string }>(`/dependencies/${id}/send-email`),

    startTimer: (id: string, activity?: string, notes?: string) =>
      api.post<TimeEntry>(`/dependencies/${id}/start-timer`, { activity, notes }),

    stopTimer: (id: string) => api.post<TimeEntry>(`/dependencies/${id}/stop-timer`),
  },

  reminders: {
    list: (dependencyId?: string) =>
      api.get<Reminder[]>(`/reminders${dependencyId ? `?dependency_id=${dependencyId}` : ""}`),

    get: (id: string) => api.get<Reminder>(`/reminders/${id}`),
  },

  reminderSchedules: {
    list: () => api.get<ReminderSchedule[]>(`/reminder-schedules`),

    get: (id: string) => api.get<ReminderSchedule>(`/reminder-schedules/${id}`),

    create: (data: ReminderScheduleCreate) =>
      api.post<ReminderSchedule>(`/reminder-schedules`, data),

    update: (id: string, data: ReminderScheduleUpdate) =>
      api.patch<ReminderSchedule>(`/reminder-schedules/${id}`, data),
  },

  timeEntries: {
    list: (dependencyId?: string) =>
      api.get<TimeEntry[]>(`/time-entries${dependencyId ? `?dependency_id=${dependencyId}` : ""}`),

    get: (id: string) => api.get<TimeEntry>(`/time-entries/${id}`),

    create: (data: TimeEntryCreate) => api.post<TimeEntry>(`/time-entries`, data),
  },
};

// ── W-2 OCR ──────────────────────────────────────────────────────────────────

export interface W2FieldRegion {
  x: number; // normalized 0-1 relative to page_image_dims
  y: number;
  w: number;
  h: number;
}

export interface W2OcrMeta {
  source: string;
  ocr_engine: string;
  page_parsed: number;
  confidence_avg: number;
  field_confidences: Record<string, number>;
  field_regions: Record<string, W2FieldRegion>;
  page_image_b64: string;
  page_image_dims: { width: number; height: number };
}

export interface W2Box12Code {
  code: string;
  label: string;
  amount: number;
}

export interface W2Box14Item {
  description: string;
  amount: number;
}

export interface W2OcrResult {
  form: string;
  tax_year: number | null;
  control_number: string | null;
  employer: {
    name: string | null;
    ein: string | null;
    address: string | null;
    city: string | null;
    state: string | null;
    zip: string | null;
  };
  employee: {
    name: string | null;
    ssn: string | null;
    address: string | null;
    city: string | null;
    state: string | null;
    zip: string | null;
  };
  box_1_wages_tips_other_comp: number | null;
  box_2_federal_income_tax_withheld: number | null;
  box_3_social_security_wages: number | null;
  box_4_social_security_tax_withheld: number | null;
  box_5_medicare_wages_tips: number | null;
  box_6_medicare_tax_withheld: number | null;
  box_12_codes: W2Box12Code[];
  box_13: {
    statutory_employee: boolean;
    retirement_plan: boolean;
    third_party_sick_pay: boolean;
  };
  box_14_other: W2Box14Item[];
  box_15_state: string | null;
  box_15_state_employer_id: string | null;
  box_16_state_wages: number | null;
  box_17_state_income_tax: number | null;
  _meta: W2OcrMeta;
}

export async function ocrW2(file: File): Promise<W2OcrResult> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE}/api/ocr/w2`, { method: "POST", body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail ?? "OCR request failed");
  }
  return res.json();
}
