import { authHeaders, clearSession, getToken } from "./auth";
import type { CoreBankingResult, DocumentStatusEvent, PrepareResponse, RunEvent, ScenarioSummary } from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000";

async function parseErrorDetail(res: Response): Promise<string> {
  try {
    const body = await res.json();
    return body.detail || `Request failed with status ${res.status}`;
  } catch {
    return `Request failed with status ${res.status}`;
  }
}

/** A 401 means the session is gone (expired/invalid/never logged in) —
 * clear it and bounce to /login rather than surfacing a raw API error. */
function handleUnauthorized() {
  clearSession();
  if (typeof window !== "undefined" && window.location.pathname !== "/login") {
    window.location.href = "/login";
  }
}

async function authedFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { ...authHeaders(), ...(init.headers ?? {}) },
  });
  if (res.status === 401) handleUnauthorized();
  return res;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  email: string;
}

export async function signup(email: string, password: string): Promise<AuthResponse> {
  const res = await fetch(`${API_BASE}/api/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function login(email: string, password: string): Promise<AuthResponse> {
  const res = await fetch(`${API_BASE}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function fetchMe(): Promise<{ email: string }> {
  const res = await authedFetch("/api/auth/me");
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function fetchScenarios(): Promise<ScenarioSummary[]> {
  const res = await authedFetch("/api/demo/scenarios");
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function prepareRun(body: {
  scenario_id?: string;
  uploaded_text?: string;
}): Promise<PrepareResponse> {
  const res = await authedFetch("/api/demo/prepare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

export async function approveManualReview(runId: string): Promise<{
  final_status: string;
  core_banking_result: CoreBankingResult;
  document_status_history: DocumentStatusEvent[];
}> {
  const res = await authedFetch(`/api/demo/run/${runId}/approve`, { method: "POST" });
  if (!res.ok) throw new Error(await parseErrorDetail(res));
  return res.json();
}

/** Opens the SSE stream for a run. Returns a cleanup function to close it.
 * Native EventSource can't set an Authorization header, so the token rides
 * as a query param for this one route (accepted server-side, see
 * app/security/auth.py). */
export function streamRun(
  runId: string,
  onEvent: (event: RunEvent) => void,
  onError?: (err: Event) => void,
): () => void {
  const token = getToken();
  const url = `${API_BASE}/api/demo/run/${runId}/stream${token ? `?token=${encodeURIComponent(token)}` : ""}`;
  const es = new EventSource(url);

  es.onmessage = (msg) => {
    try {
      const parsed: RunEvent = JSON.parse(msg.data);
      onEvent(parsed);
      if (parsed.type === "done" || parsed.type === "error") {
        es.close();
      }
    } catch {
      // ignore malformed frames
    }
  };

  es.onerror = (err) => {
    onError?.(err);
  };

  return () => es.close();
}
