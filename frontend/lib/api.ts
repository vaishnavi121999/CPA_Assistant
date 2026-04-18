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
