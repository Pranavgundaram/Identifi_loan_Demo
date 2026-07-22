const TOKEN_KEY = "identifi_auth_token";
const EMAIL_KEY = "identifi_auth_email";

// Stored in localStorage, not a cookie: the frontend and backend are two
// separately-deployed services on different domains (see infra/README.md),
// where cross-origin cookies need extra SameSite/domain plumbing for no
// real benefit here — this gates a demo over mock data, not real records.
export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function getEmail(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(EMAIL_KEY);
}

export function setSession(token: string, email: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
  window.localStorage.setItem(EMAIL_KEY, email);
}

export function clearSession(): void {
  window.localStorage.removeItem(TOKEN_KEY);
  window.localStorage.removeItem(EMAIL_KEY);
}

export function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}
