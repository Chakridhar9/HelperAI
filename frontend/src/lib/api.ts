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

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";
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
