export interface HealthResponse {
  ok: boolean;
  status: "healthy" | "degraded";
  app_name: string;
  version: string;
  environment: string;
  timestamp: string;
  database: {
    dialect: string;
    status: string;
  };
  demo_mode_enabled: boolean;
  dev_shortcuts_allowed: boolean;
  providers: {
    stt: Record<string, string>;
    llm: Record<string, string>;
    email: Record<string, string>;
  };
  capabilities: Record<string, string>;
  privacy_notice: string;
}

export interface AuthUser {
  id: string;
  name: string;
  email: string;
  role: "student" | "teacher";
  is_verified: boolean;
  is_demo: boolean;
  preferred_language: string;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: AuthUser;
}

export interface SubjectItem {
  id: string;
  name: string;
  classroom_id: string;
  created_at: string;
}

export interface ClassroomItem {
  id: string;
  name: string;
  description: string;
  teacher_id: string;
  teacher_name: string;
  code: string;
  created_at: string;
  subjects: SubjectItem[];
  member_count: number;
}

export interface ClassroomListResponse {
  classrooms: ClassroomItem[];
}

export interface JoinClassroomResponse {
  ok: boolean;
  message: string;
  classroom: ClassroomItem | null;
}

export class ApiClientError extends Error {
  statusCode: number;

  constructor(message: string, statusCode = 0) {
    super(message);
    this.name = "ApiClientError";
    this.statusCode = statusCode;
  }
}

function resolveApiBase(): string {
  const envUrl = import.meta.env.VITE_API_BASE_URL;
  if (!envUrl || !envUrl.trim()) {
    return "/api/v1";
  }
  const clean = envUrl.trim().replace(/\/+$/, "");
  if (clean.endsWith("/api/v1")) {
    return clean;
  }
  return `${clean}/api/v1`;
}

export const API_BASE = resolveApiBase();
const TOKEN_STORAGE_KEY = "helperai_access_token";

export function getStoredToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string): void {
  try {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } catch {
    // Ignore storage errors
  }
}

export function clearStoredToken(): void {
  try {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage errors
  }
}

export async function apiRequest<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  const token = getStoredToken();
  const authHeader: Record<string, string> = token
    ? { Authorization: `Bearer ${token}` }
    : {};

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...authHeader,
        ...(options?.headers || {}),
      },
    });
  } catch {
    throw new ApiClientError(
      "Unable to reach the HelperAI backend server. Confirm the API service is running."
    );
  }

  const contentType = response.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const payload = isJson ? await response.json() : null;

  if (!response.ok) {
    const serverMessage =
      payload?.error?.message ||
      payload?.detail ||
      `Request failed with HTTP ${response.status}.`;
    throw new ApiClientError(serverMessage, response.status);
  }

  return payload as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/health");
}

// ---------------------------------------------------------------------------
// Auth API
// ---------------------------------------------------------------------------

export function registerUser(input: {
  name: string;
  email: string;
  password: string;
  role: "student" | "teacher";
  preferred_language?: string;
}): Promise<TokenResponse> {
  return apiRequest<TokenResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function loginUser(input: {
  email: string;
  password: string;
}): Promise<TokenResponse> {
  return apiRequest<TokenResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function demoLoginStudent(): Promise<TokenResponse> {
  return apiRequest<TokenResponse>("/auth/demo/student", {
    method: "POST",
  });
}

export function demoLoginTeacher(): Promise<TokenResponse> {
  return apiRequest<TokenResponse>("/auth/demo/teacher", {
    method: "POST",
  });
}

export function fetchMe(): Promise<AuthUser> {
  return apiRequest<AuthUser>("/auth/me");
}

// ---------------------------------------------------------------------------
// Classroom API
// ---------------------------------------------------------------------------

export function listClassrooms(): Promise<ClassroomListResponse> {
  return apiRequest<ClassroomListResponse>("/classrooms");
}

export function createClassroom(input: {
  name: string;
  description?: string;
}): Promise<ClassroomItem> {
  return apiRequest<ClassroomItem>("/classrooms", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function joinClassroom(code: string): Promise<JoinClassroomResponse> {
  return apiRequest<JoinClassroomResponse>("/classrooms/join", {
    method: "POST",
    body: JSON.stringify({ code }),
  });
}

export function addClassroomSubject(
  classroomId: string,
  name: string
): Promise<SubjectItem> {
  return apiRequest<SubjectItem>(`/classrooms/${classroomId}/subjects`, {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}

// ---------------------------------------------------------------------------
// Voice / STT API
// ---------------------------------------------------------------------------

export interface TranscriptionResponse {
  ok: boolean;
  transcript: string;
  detected_language: string;
  confidence: number | null;
  low_confidence: boolean;
  confidence_warning: string | null;
  provider: string;
  latency_ms: number;
  warnings: string[];
  fallback_used: boolean;
  attempts: Array<{
    provider: string;
    success: boolean;
    latency_ms: number;
    error: string | null;
  }>;
  audio_retained: boolean;
  privacy_note: string;
}

export interface STTStatusResponse {
  providers: Record<string, { configured: boolean; status: string }>;
  any_configured: boolean;
  text_fallback_available: boolean;
}

/** Upload audio blob for transcription. Audio is never stored server-side. */
export async function transcribeAudio(
  audioBlob: Blob,
  filename: string,
  languageHint: string = "auto"
): Promise<TranscriptionResponse> {
  const token = getStoredToken();
  const authHeader: Record<string, string> = token
    ? { Authorization: `Bearer ${token}` }
    : {};

  const formData = new FormData();
  formData.append("audio", audioBlob, filename);
  formData.append("language_hint", languageHint);

  let response: Response;
  try {
    response = await fetch(`${API_BASE}/voice/transcribe`, {
      method: "POST",
      headers: authHeader,
      body: formData,
    });
  } catch {
    throw new ApiClientError(
      "Unable to reach the HelperAI backend. Check the API server is running."
    );
  }

  const contentType = response.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const payload = isJson ? await response.json() : null;

  if (!response.ok) {
    const serverMessage =
      payload?.error?.message ||
      payload?.detail ||
      `Transcription failed with HTTP ${response.status}.`;
    throw new ApiClientError(serverMessage, response.status);
  }
  return payload as TranscriptionResponse;
}

export function fetchSTTStatus(): Promise<STTStatusResponse> {
  return apiRequest<STTStatusResponse>("/voice/stt-status");
}

// ---------------------------------------------------------------------------
// Stage 5: AI Doubt Understanding & Clarification API
// ---------------------------------------------------------------------------

export interface DoubtAnalysis {
  original_text: string;
  detected_language: string;
  subject: string | null;
  topic: string | null;
  subtopic: string | null;
  context: string | null;
  student_intent: string;
  missing_information: string[];
  confidence_score: number;
  needs_clarification: boolean;
  clarification_question: string | null;
  suggested_clarification_options: string[];
  structured_title: string;
  structured_question: string;
  context_notes: string | null;
  ai_enhanced: boolean;
  provider: string;
  latency_ms: number;
  warnings: string[];
}

export interface DoubtAnalysisResponse {
  ok: boolean;
  analysis: DoubtAnalysis;
  fallback_used: boolean;
  primary_provider: string;
  attempts: Array<{
    provider: string;
    success: boolean;
    latency_ms: number;
    error: string | null;
  }>;
  ai_enhanced: boolean;
}

export interface ConceptExplanation {
  topic: string;
  explanation: string;
  key_points: string[];
  example: string | null;
  analogy: string | null;
  provider: string;
  latency_ms: number;
}

export interface ConceptExplanationResponse {
  ok: boolean;
  explanation: ConceptExplanation;
  fallback_used: boolean;
  attempts: Array<{
    provider: string;
    success: boolean;
    latency_ms: number;
    error: string | null;
  }>;
}

export interface TeacherReadyDoubt {
  original_text: string;
  structured_title: string;
  structured_question: string;
  subject: string | null;
  topic: string | null;
  subtopic: string | null;
  context_notes: string | null;
  detected_language: string;
  confirmed_by_student: boolean;
  is_anonymous: boolean;
}

export interface TeacherReadyPreviewResponse {
  ok: boolean;
  doubt: TeacherReadyDoubt;
  ready_for_submission: boolean;
}

export interface LLMStatusResponse {
  providers: Record<string, { configured: boolean; status: string }>;
  any_external_configured: boolean;
  fallback_available: boolean;
  active_primary: string;
}

export function analyzeDoubt(
  text: string,
  languageHint: string = "auto",
  contextHistory?: Array<{ role: string; content: string }>
): Promise<DoubtAnalysisResponse> {
  return apiRequest<DoubtAnalysisResponse>("/doubt/analyze", {
    method: "POST",
    body: JSON.stringify({
      text,
      language_hint: languageHint,
      context_history: contextHistory,
    }),
  });
}

export function clarifyDoubt(
  originalText: string,
  clarificationQuestion: string,
  studentAnswer: string,
  previousAnalysis?: DoubtAnalysis | Record<string, unknown>
): Promise<DoubtAnalysisResponse> {
  return apiRequest<DoubtAnalysisResponse>("/doubt/clarify", {
    method: "POST",
    body: JSON.stringify({
      original_text: originalText,
      clarification_question: clarificationQuestion,
      student_answer: studentAnswer,
      previous_analysis: previousAnalysis,
    }),
  });
}

export function explainConcept(
  topic: string,
  context?: string,
  language: string = "en"
): Promise<ConceptExplanationResponse> {
  return apiRequest<ConceptExplanationResponse>("/doubt/explain", {
    method: "POST",
    body: JSON.stringify({
      topic,
      context,
      language,
    }),
  });
}

export function previewTeacherReady(
  data: TeacherReadyDoubt
): Promise<TeacherReadyPreviewResponse> {
  return apiRequest<TeacherReadyPreviewResponse>("/doubt/preview", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export function fetchLLMStatus(): Promise<LLMStatusResponse> {
  return apiRequest<LLMStatusResponse>("/doubt/status");
}

// ---------------------------------------------------------------------------
// Stage 6: Doubts Workflow API (Submission, Thread, Lifecycle)
// ---------------------------------------------------------------------------

export type DoubtStatus = "SUBMITTED" | "OPEN" | "ANSWERED" | "RESOLVED";
export type DoubtPriority = "LOW" | "NORMAL" | "HIGH" | "URGENT";

export interface DoubtReplyItem {
  id: string;
  doubt_id: string;
  author_id: string | null;
  author_name: string;
  author_role: "student" | "teacher";
  message: string;
  created_at: string;
  updated_at: string | null;
}

export interface DoubtItem {
  id: string;
  student_id: string | null;
  student_name: string;
  classroom_id: string;
  classroom_name: string;
  subject: string | null;
  original_transcript: string;
  structured_title: string;
  structured_question: string;
  topic: string | null;
  subtopic: string | null;
  context_notes: string | null;
  original_language: string;
  is_anonymous: boolean;
  priority: DoubtPriority;
  status: DoubtStatus;
  created_at: string;
  updated_at: string;
  answered_at: string | null;
  resolved_at: string | null;
  reply_count: number;
  replies: DoubtReplyItem[];
  is_mine: boolean;
}

export interface CreateDoubtPayload {
  classroom_id: string;
  subject?: string | null;
  original_transcript: string;
  structured_title: string;
  structured_question: string;
  topic?: string | null;
  subtopic?: string | null;
  context_notes?: string | null;
  original_language?: string;
  is_anonymous?: boolean;
  priority?: string;
  idempotency_key?: string;
}

export interface DoubtListResponse {
  ok: boolean;
  doubts: DoubtItem[];
  total: number;
}

export interface DoubtDetailResponse {
  ok: boolean;
  doubt: DoubtItem;
}

export interface DoubtReplyResponse {
  ok: boolean;
  reply: DoubtReplyItem;
  updated_status: DoubtStatus;
}

export function createDoubt(payload: CreateDoubtPayload): Promise<DoubtDetailResponse> {
  return apiRequest<DoubtDetailResponse>("/doubts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listDoubts(params?: {
  classroom_id?: string;
  status?: string;
  subject?: string;
  priority?: string;
  search?: string;
  mine_only?: boolean;
  limit?: number;
  offset?: number;
}): Promise<DoubtListResponse> {
  const query = new URLSearchParams();
  if (params?.classroom_id) query.set("classroom_id", params.classroom_id);
  if (params?.status) query.set("status", params.status);
  if (params?.subject && params.subject !== "All Subjects") query.set("subject", params.subject);
  if (params?.priority) query.set("priority", params.priority);
  if (params?.search) query.set("search", params.search);
  if (params?.mine_only !== undefined) query.set("mine_only", String(params.mine_only));
  if (params?.limit) query.set("limit", String(params.limit));
  if (params?.offset) query.set("offset", String(params.offset));

  const qs = query.toString();
  return apiRequest<DoubtListResponse>(`/doubts${qs ? `?${qs}` : ""}`);
}

export function getDoubt(doubtId: string): Promise<DoubtDetailResponse> {
  return apiRequest<DoubtDetailResponse>(`/doubts/${doubtId}`);
}

export function postDoubtReply(doubtId: string, message: string): Promise<DoubtReplyResponse> {
  return apiRequest<DoubtReplyResponse>(`/doubts/${doubtId}/replies`, {
    method: "POST",
    body: JSON.stringify({ message }),
  });
}

export function updateDoubtStatus(
  doubtId: string,
  status?: DoubtStatus,
  priority?: DoubtPriority
): Promise<DoubtDetailResponse> {
  return apiRequest<DoubtDetailResponse>(`/doubts/${doubtId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status, priority }),
  });
}

// ---------------------------------------------------------------------------
// Stage 7: Notification Types & API Functions
// ---------------------------------------------------------------------------

export interface NotificationItem {
  id: string;
  user_id: string;
  classroom_id: string;
  doubt_id: string | null;
  notification_type: "teacher_reply" | "new_doubt" | "doubt_status_changed";
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
  read_at: string | null;
}

export interface NotificationListResponse {
  ok: boolean;
  notifications: NotificationItem[];
  unread_count: number;
}

export interface NotificationUpdateResponse {
  ok: boolean;
  notification: NotificationItem;
  unread_count: number;
}

export interface NotificationReadAllResponse {
  ok: boolean;
  marked_count: number;
  unread_count: number;
}

export function listNotifications(params?: {
  limit?: number;
  unread_only?: boolean;
}): Promise<{ ok: boolean; notifications: NotificationItem[]; unread_count: number }> {
  const query = new URLSearchParams();
  if (params?.limit) query.set("limit", String(params.limit));
  if (params?.unread_only !== undefined) query.set("unread_only", String(params.unread_only));
  const qs = query.toString();
  return apiRequest<{ ok: boolean; notifications: NotificationItem[]; unread_count: number }>(
    `/notifications${qs ? `?${qs}` : ""}`
  );
}

export function markNotificationAsRead(notificationId: string): Promise<NotificationUpdateResponse> {
  return apiRequest<NotificationUpdateResponse>(`/notifications/${notificationId}/read`, {
    method: "PATCH",
  });
}

export function markAllNotificationsAsRead(): Promise<NotificationReadAllResponse> {
  return apiRequest<NotificationReadAllResponse>("/notifications/read-all", {
    method: "POST",
  });
}
