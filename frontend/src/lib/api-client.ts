import type {
  ArtifactItem,
  AuthSessionResponse,
  AuthStatus,
  Conversation,
  ConversationDetail,
  ConversationSearchHit,
  ModelsCatalogueResponse,
  NormalizedApiError,
  OwnerProviderStatus,
  OwnerProvidersResponse,
  PluginItem,
  Project,
  ProjectFile,
  TokenUsage,
  UserPreferences,
} from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL?.trim() || "/api").replace(/\/+$/, "");
const SESSION_TOKEN_KEY = "atomic_ai_session_token";

export function getStoredSessionToken(): string | null {
  return localStorage.getItem(SESSION_TOKEN_KEY);
}

export function setStoredSessionToken(token: string | null): void {
  if (token) localStorage.setItem(SESSION_TOKEN_KEY, token);
  else localStorage.removeItem(SESSION_TOKEN_KEY);
}

function getClientId(): string {
  const key = "atomic_ai_client_id";
  let existing = localStorage.getItem(key);
  if (!existing) {
    existing = crypto.randomUUID ? crypto.randomUUID() : `client-${Date.now()}`;
    localStorage.setItem(key, existing);
  }
  return existing;
}

export class ApiRequestError extends Error {
  readonly detail: NormalizedApiError;
  readonly status: number;

  constructor(detail: NormalizedApiError, status: number) {
    super(detail.message);
    this.detail = detail;
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("X-Client-Id", getClientId());
  const sessionToken = getStoredSessionToken();
  if (sessionToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${sessionToken}`);
  }
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let errDetail: NormalizedApiError = {
      code: "http_error",
      message: `Request failed with status ${res.status}.`,
      retryable: res.status >= 500,
    };
    try {
      const body = await res.json();
      if (body?.error?.message) {
        errDetail = body.error;
      }
    } catch {
      // ignore non-json error bodies
    }
    throw new ApiRequestError(errDetail, res.status);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export const apiClient = {
  // Auth & Credits
  getMe: () => request<AuthStatus>("/auth/me"),
  loginWithFirebase: (idToken: string) =>
    request<AuthSessionResponse>("/auth/firebase", {
      method: "POST",
      body: JSON.stringify({ id_token: idToken }),
    }),
  loginAsOwner: (payload: { token: string; email?: string; name?: string }) =>
    request<AuthSessionResponse>("/auth/owner", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  applyReferral: (code: string) =>
    request<AuthStatus>("/auth/referral", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),

  // Models
  getModels: () => request<ModelsCatalogueResponse>("/models"),
  refreshModels: () => request<ModelsCatalogueResponse>("/models/refresh", { method: "POST" }),

  // Conversations
  listConversations: (params?: { archived?: boolean; starred?: boolean; project_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.archived !== undefined) qs.set("archived", String(params.archived));
    if (params?.starred !== undefined) qs.set("starred", String(params.starred));
    if (params?.project_id) qs.set("project_id", params.project_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<Conversation[]>(`/conversations${suffix}`);
  },
  searchConversations: (q: string) =>
    request<ConversationSearchHit[]>(`/conversations/search?q=${encodeURIComponent(q)}`),
  createConversation: (payload: {
    title?: string;
    model_id?: string;
    provider_id?: string;
    project_id?: string | null;
  }) => request<Conversation>("/conversations", { method: "POST", body: JSON.stringify(payload) }),
  getConversation: (id: string) => request<ConversationDetail>(`/conversations/${id}`),
  updateConversation: (
    id: string,
    payload: Partial<Pick<Conversation, "title" | "model_id" | "provider_id" | "is_archived" | "is_starred" | "project_id">>
  ) => request<Conversation>(`/conversations/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteConversation: (id: string) => request<void>(`/conversations/${id}`, { method: "DELETE" }),
  clearConversation: (id: string) =>
    request<ConversationDetail>(`/conversations/${id}/clear`, { method: "POST" }),
  exportConversation: (id: string) => request<ConversationDetail>(`/conversations/${id}/export`),

  // Projects
  listProjects: () => request<Project[]>("/projects"),
  createProject: (payload: { name: string; description?: string; instructions?: string }) =>
    request<Project>("/projects", { method: "POST", body: JSON.stringify(payload) }),
  updateProject: (id: string, payload: { name?: string; description?: string; instructions?: string }) =>
    request<Project>(`/projects/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteProject: (id: string) => request<void>(`/projects/${id}`, { method: "DELETE" }),
  addProjectFile: (
    projectId: string,
    payload: { filename: string; mime_type: string; content_text: string }
  ) => request<ProjectFile>(`/projects/${projectId}/files`, { method: "POST", body: JSON.stringify(payload) }),
  deleteProjectFile: (projectId: string, fileId: string) =>
    request<void>(`/projects/${projectId}/files/${fileId}`, { method: "DELETE" }),

  // Preferences
  getPreferences: () => request<UserPreferences>("/preferences"),
  updatePreferences: (payload: Partial<UserPreferences>) =>
    request<UserPreferences>("/preferences", { method: "PATCH", body: JSON.stringify(payload) }),

  // Plugins
  listPlugins: () => request<PluginItem[]>("/plugins"),
  updatePlugin: (id: string, payload: { enabled?: boolean; config?: Record<string, unknown> }) =>
    request<PluginItem>(`/plugins/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),

  // Owner Admin (requires X-Owner-Token)
  getOwnerProviders: (ownerToken: string, refresh = false) =>
    request<OwnerProvidersResponse>(`/admin/providers?refresh=${refresh}`, {
      headers: { "X-Owner-Token": ownerToken },
    }),
  validateOwnerProvider: (ownerToken: string, providerId: string) =>
    request<OwnerProviderStatus>(`/admin/providers/${providerId}/validate`, {
      method: "POST",
      headers: { "X-Owner-Token": ownerToken },
    }),
};

export interface StreamMetaEvent {
  conversation_id: string;
  conversation_title: string;
  user_message_id: string | null;
  provider_id: string;
  provider_name: string;
  model_id: string;
  model_name: string;
  auto_selected: boolean;
  auto_reason?: string;
}

export interface StreamDoneEvent {
  conversation_id: string;
  message_id: string;
  provider_id: string;
  provider_name: string;
  model_id: string;
  model_name: string;
  usage: TokenUsage;
  latency_ms: number;
  artifact?: ArtifactItem | null;
}

export type ArtifactLifecycleStatus =
  | "queued"
  | "planning"
  | "designing"
  | "generating"
  | "testing"
  | "completed"
  | "failed";

export interface StreamArtifactStartEvent {
  project_type: "website" | "game" | "application" | "image" | "video";
  status?: ArtifactLifecycleStatus;
  stage: string;
  aspect_ratio?: string;
  dimensions?: string;
}

export interface StreamArtifactStageEvent {
  status?: ArtifactLifecycleStatus;
  stage: string;
}

export interface StreamHandlers {
  onMeta?: (meta: StreamMetaEvent) => void;
  onDelta?: (text: string) => void;
  onArtifactStart?: (ev: StreamArtifactStartEvent) => void;
  onArtifactStage?: (ev: StreamArtifactStageEvent) => void;
  onArtifactReady?: (artifact: ArtifactItem) => void;
  onDone?: (done: StreamDoneEvent) => void;
  onError?: (err: NormalizedApiError) => void;
}

export async function streamChatCompletion(
  payload: Record<string, unknown>,
  handlers: StreamHandlers,
  signal: AbortSignal
): Promise<void> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    "X-Client-Id": getClientId(),
  };
  const sessionToken = getStoredSessionToken();
  if (sessionToken) {
    headers["Authorization"] = `Bearer ${sessionToken}`;
  }
  const res = await fetch(`${API_BASE}/chat/completions`, {
    method: "POST",
    headers,
    body: JSON.stringify({ ...payload, stream: true }),
    signal,
  });

  if (!res.ok) {
    let err: NormalizedApiError = {
      code: "stream_http_error",
      message: `Request failed with status ${res.status}.`,
      retryable: res.status >= 500,
    };
    try {
      const body = await res.json();
      if (body?.error?.message) err = body.error;
    } catch {
      // ignore
    }
    handlers.onError?.(err);
    return;
  }

  const reader = res.body?.getReader();
  if (!reader) {
    handlers.onError?.({
      code: "stream_unavailable",
      message: "Browser response stream is unavailable.",
      retryable: true,
    });
    return;
  }

  const decoder = new TextDecoder();
  let buffer = "";
  let currentEvent = "message";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      if (line.startsWith("event:")) {
        currentEvent = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        const rawData = line.slice(5).trim();
        if (!rawData) continue;
        try {
          const parsed = JSON.parse(rawData);
          if (currentEvent === "meta") handlers.onMeta?.(parsed as StreamMetaEvent);
          else if (currentEvent === "delta") handlers.onDelta?.(parsed.text ?? "");
          else if (currentEvent === "artifact_start")
            handlers.onArtifactStart?.(parsed as StreamArtifactStartEvent);
          else if (currentEvent === "artifact_stage")
            handlers.onArtifactStage?.(parsed as StreamArtifactStageEvent);
          else if (currentEvent === "artifact_ready")
            handlers.onArtifactReady?.(parsed as ArtifactItem);
          else if (currentEvent === "done") handlers.onDone?.(parsed as StreamDoneEvent);
          else if (currentEvent === "error") handlers.onError?.(parsed as NormalizedApiError);
        } catch {
          // ignore malformed event chunk
        }
      } else if (line === "") {
        currentEvent = "message";
      }
    }
  }
}
