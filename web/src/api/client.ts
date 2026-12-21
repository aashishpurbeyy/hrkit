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

/** What people see for any failure that isn't their own to fix: server errors, network drops, bad responses. */
export const GENERIC_ERROR = "Something went wrong";

/**
 * Error raised for any failed request. `message` is always safe to show: the API's own message
 * for a 4xx (such as "Incorrect email or password"), otherwise GENERIC_ERROR.
 * Status 0 means the request never got a response.
 */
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

  let response: Response;
  try {
    response = await fetch(`${API}${path}`, { ...init, headers });
  } catch (cause) {
    throw failure(0, "network_error", cause);
  }

  if (response.status === 401 && session) {
    saveSession(null);
    window.dispatchEvent(new Event(UNAUTHORISED_EVENT));
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const error = body?.error;
    // FastAPI's own validation errors come as a list of { loc, msg } in `detail`.
    if (response.status === 422 && Array.isArray(body?.detail)) {
      throw new ApiError(422, "invalid_fields", "Some details need fixing.", fieldErrorsFrom(body.detail));
    }
    const message = error?.message ?? (typeof body?.detail === "string" ? body.detail : null);
    // Only a client error with a message from the API is shown as is; anything else is generic.
    if (response.status >= 500 || !message) {
      throw failure(response.status, error?.code ?? "http_error", body);
    }
    throw new ApiError(response.status, error?.code ?? "http_error", message, error?.details ?? body?.detail);
  }
  if (response.status === 204) return undefined as T;
  try {
    return (await response.json()) as T;
  } catch (cause) {
    throw failure(response.status, "bad_response", cause);
  }
}

/** Field name → message, for highlighting form fields. */
export type FieldErrors = Record<string, string>;

function fieldErrorsFrom(detail: { loc?: unknown[]; msg?: string }[]): FieldErrors {
  const errors: FieldErrors = {};
  for (const item of detail) {
    const field = item.loc?.filter((part) => part !== "body").join(".");
    if (field && item.msg && !errors[field]) {
      // Pydantic prefixes custom messages with "Value error, ".
      const msg = item.msg.replace(/^Value error, /, "");
      errors[field] = msg.charAt(0).toUpperCase() + msg.slice(1);
    }
  }
  return errors;
}

/** Per-field messages from a failed save, if the API gave any. */
export function fieldErrors(error: unknown): FieldErrors {
  if (!(error instanceof ApiError) || !error.details || typeof error.details !== "object") return {};
  return error.code === "invalid_fields" ? (error.details as FieldErrors) : {};
}

/** A generic error for the screen; the real cause goes to the console for debugging. */
function failure(status: number, code: string, cause: unknown): ApiError {
  console.error(`API request failed (${status || "no response"})`, cause);
  return new ApiError(status, code, GENERIC_ERROR);
}

/** The text to show for any error: an ApiError's safe message, or GENERIC_ERROR for anything else. */
export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : GENERIC_ERROR;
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
