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

export class ApiClientError extends Error {
  statusCode: number;

  constructor(message: string, statusCode = 0) {
    super(message);
    this.name = "ApiClientError";
    this.statusCode = statusCode;
  }
}

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";

export async function apiRequest<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: {
        "Content-Type": "application/json",
        ...(options?.headers || {}),
      },
      ...options,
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
