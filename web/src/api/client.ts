// Small fetch wrapper for the HRKit API.
// Every call goes to /api/v1/... on this site's own origin: the Vite proxy (dev) or the
// Vercel rewrite (production) passes it on to FastAPI, so no API URL or CORS setup is needed.

const API = "/api/v1";
const TOKEN_KEY = "hrkit.session";

export type Role = "admin" | "hr_manager" | "payroll_officer" | "recruiter" | "employee";

export interface Session {
  token: string;
  role: Role;
  expiresAt: number; // epoch milliseconds
}

export interface Page<T> {
  items: T[];
  total: number;
  skip: number;
  limit: number;
}

/** Error raised for any non-2xx response, carrying the API's `{ error: { code, message } }` body. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: unknown,
  ) {
    super(message);
  }
}

export function loadSession(): Session | null {
  const raw = localStorage.getItem(TOKEN_KEY);
  if (!raw) return null;
  try {
    const session = JSON.parse(raw) as Session;
    return session.expiresAt > Date.now() ? session : null;
  } catch {
    return null;
  }
}

export function saveSession(session: Session | null): void {
  if (session) localStorage.setItem(TOKEN_KEY, JSON.stringify(session));
  else localStorage.removeItem(TOKEN_KEY);
}

/** Fired when the API rejects the token, so the app can send the user back to the login page. */
export const UNAUTHORISED_EVENT = "hrkit:unauthorised";

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const session = loadSession();
  if (session) headers.set("Authorization", `Bearer ${session.token}`);
  if (init.body && !(init.body instanceof URLSearchParams) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API}${path}`, { ...init, headers });

  if (response.status === 401 && session) {
    saveSession(null);
    window.dispatchEvent(new Event(UNAUTHORISED_EVENT));
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const error = body?.error;
    throw new ApiError(
      response.status,
      error?.code ?? "http_error",
      error?.message ?? (typeof body?.detail === "string" ? body.detail : `Request failed (${response.status})`),
      error?.details ?? body?.detail,
    );
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  role: Role;
}

/** Sign in with email and password (sent as an OAuth2 password form, as FastAPI expects). */
export async function login(email: string, password: string): Promise<Session> {
  const token = await api<TokenResponse>("/auth/login", {
    method: "POST",
    body: new URLSearchParams({ username: email, password }),
  });
  const session: Session = {
    token: token.access_token,
    role: token.role,
    expiresAt: Date.now() + token.expires_in * 1000,
  };
  saveSession(session);
  return session;
}
