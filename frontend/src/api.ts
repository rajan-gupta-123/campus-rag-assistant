const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1"

export type Role = "admin" | "employee"
export type HubScope = "personal" | "university"
export type AccountType = "student" | "teacher"

export interface AccountRequestInput {
  name: string
  email: string
  password: string
  account_type: AccountType
  student_id?: string
  teacher_id?: string
}

export interface AccountApproval {
  request_id: string
  name: string
  email: string
  account_type: AccountType
  student_id: string | null
  teacher_id: string | null
  status: "pending" | "approved" | "denied"
  created_at: string | null
}

export interface User {
  id: string
  name: string
  email: string
  role: Role
  account_type?: AccountType
}

export interface DocumentRecord {
  document_id: string
  filename: string
  file_type: string
  file_size_bytes: number
  upload_status: string
  ingestion_status: string
  version: number
  chunk_count: number
  hub_scope: HubScope
  uploaded_at: string
  indexed_at: string | null
}

export interface IngestionJob {
  job_id: string
  document_id: string
  status: "queued" | "processing" | "completed" | "failed"
  current_stage: string | null
  status_message?: string | null
  progress: number
  stages: { name: string; status: string; duration_ms: number | null }[]
  total_chunks: number
  error_message: string | null
  created_at: string
  completed_at: string | null
}

export interface Source {
  source_id: string
  document_id: string
  filename: string
  chunk_index: number
}

export interface FeedbackMessageInput {
  question: string
  answer: string
  sources: { document_id: string; filename: string; chunk_index: number }[]
}

export interface ChatFeedbackInput {
  hub: HubScope
  trigger: "clear_chat" | "logout"
  rating: number
  tags: string[]
  comment?: string
  message_count: number
  include_chat: boolean
  messages: FeedbackMessageInput[]
}

export interface FeedbackRecord {
  feedback_id: string
  user_id: string
  user_name: string
  user_email: string
  user_role: string
  hub_scope: HubScope
  trigger: "clear_chat" | "logout"
  rating: number
  tags: string[]
  comment: string | null
  message_count: number
  include_chat: boolean
  messages: FeedbackMessageInput[]
  created_at: string | null
}

export interface FeedbackSummary {
  total_count: number
  average_rating: number
  low_rating_count: number
  rating_breakdown: Record<string, number>
  top_tags: { tag: string; count: number }[]
}

export interface FeedbackResponse {
  summary: FeedbackSummary
  feedback: FeedbackRecord[]
}

export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = "ApiError"
    this.status = status
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json")
  }
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: "include",
  })
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const message =
      typeof body === "object" &&
      body !== null &&
      "error" in body &&
      typeof body.error === "object" &&
      body.error !== null &&
      "message" in body.error &&
      typeof body.error.message === "string"
        ? body.error.message
        : "The request could not be completed."
    throw new ApiError(message, response.status)
  }
  return body as T
}

export const api = {
  login: (email: string, password: string, role?: Role) =>
    request<{ user: User }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password, role }),
    }),
  submitAccountRequest: (accountRequest: AccountRequestInput) =>
    request<{ request_id: string; message: string }>("/auth/signup", {
      method: "POST",
      body: JSON.stringify(accountRequest),
    }),
  accountApprovals: () =>
    request<{ requests: AccountApproval[] }>("/account-approvals"),
  approveAccountRequest: (requestId: string) =>
    request<{ request: AccountApproval }>(`/account-approvals/${encodeURIComponent(requestId)}/approve`, {
      method: "POST",
    }),
  denyAccountRequest: (requestId: string) =>
    request<{ request: AccountApproval }>(`/account-approvals/${encodeURIComponent(requestId)}/deny`, {
      method: "POST",
    }),
  me: () => request<{ user: User }>("/auth/me"),
  logout: () => request<{ success: boolean }>("/auth/logout", { method: "POST" }),
  documents: (hub: HubScope) =>
    request<{ documents: DocumentRecord[] }>(`/documents?hub=${hub}`),
  upload: (file: File, hub: HubScope) => {
    const data = new FormData()
    data.append("file", file)
    return request<DocumentRecord>(`/documents/upload?hub=${hub}`, { method: "POST", body: data })
  },
  removeDocument: (id: string) =>
    request<{ document_id: string; status: string }>(`/documents/${id}`, { method: "DELETE" }),
  startIngestion: (documentId: string, hub: HubScope) =>
    request<IngestionJob>("/ingestion/start", {
      method: "POST",
      body: JSON.stringify({ document_id: documentId, hub }),
    }),
  jobs: (hub: HubScope) => request<{ jobs: IngestionJob[] }>(`/ingestion?hub=${hub}`),
  job: (id: string, hub: HubScope) => request<IngestionJob>(`/ingestion/${id}/status?hub=${hub}`),
  retry: (id: string, hub: HubScope) =>
    request<IngestionJob>(`/ingestion/${id}/retry?hub=${hub}`, { method: "POST" }),
  health: () => request<HealthSnapshot>("/health"),
  chat: (question: string, hub: HubScope) =>
    request<{ answer: string; sources: Source[]; response_time_ms: number }>("/chat", {
      method: "POST",
      body: JSON.stringify({ question, hub }),
    }),
  submitFeedback: (payload: ChatFeedbackInput) =>
    request<{ feedback_id: string; message: string }>("/feedback", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  feedback: () => request<FeedbackResponse>("/feedback"),
  submitSupport: (topic: string, details: string) =>
    request<{ request_id: string; message: string }>("/support", {
      method: "POST",
      body: JSON.stringify({ topic, details }),
    }),
}

export interface HealthSnapshot {
  status: string
  checked_at: string
  services: { name: string; status: string; latency_ms?: number; message?: string }[]
}
