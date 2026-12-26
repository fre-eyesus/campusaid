/**
 * Typed API client for the CampusAid backend.
 *
 * Requests go to the same-origin `/api/v1` path, which Next.js proxies to FastAPI,
 * so cookies stay first-party. Every non-2xx response is normalised into `ApiError`
 * using the backend's `{ error: { code, message, details } }` envelope.
 */

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "/api/v1";

export type ApiErrorBody = {
  error: { code: string; message: string; details?: unknown };
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details?: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const NETWORK_ERROR_MESSAGE = "Unable to reach CampusAid. Check your connection and try again.";

function isErrorBody(value: unknown): value is ApiErrorBody {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const error = (value as { error: unknown }).error;
  return (
    typeof error === "object" &&
    error !== null &&
    typeof (error as { code?: unknown }).code === "string" &&
    typeof (error as { message?: unknown }).message === "string"
  );
}

export type RequestOptions = Omit<RequestInit, "body"> & {
  body?: unknown;
  /** Internal: set on the retry after a session refresh so it happens only once. */
  _retried?: boolean;
};

const CSRF_COOKIE = "ca_csrf";
const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
// These endpoints manage the session themselves, so a 401 from them is final.
const NO_REFRESH_PATHS = ["/auth/login", "/auth/register", "/auth/refresh", "/auth/logout"];

export function readCookie(name: string): string | undefined {
  if (typeof document === "undefined") return undefined;
  const match = document.cookie.split("; ").find((part) => part.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : undefined;
}

let refreshInFlight: Promise<boolean> | null = null;

/**
 * Renew the session once, sharing one request between concurrent callers and tabs.
 *
 * Every renewal replaces the refresh token, and the server treats a second use of the old one
 * as theft. So tabs take turns, and a tab that finds the session already renewed (the CSRF
 * cookie changed since `csrfBefore`) uses it instead of renewing again.
 */
function refreshSession(csrfBefore: string | undefined): Promise<boolean> {
  const renew = async () => {
    const csrf = readCookie(CSRF_COOKIE);
    if (!csrf) return false; // signed out, or no session to renew
    if (csrf !== csrfBefore) return true;
    const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
      method: "POST",
      credentials: "include",
      headers: { Accept: "application/json", "X-CSRF-Token": csrf },
    });
    return response.ok;
  };
  // Locks need HTTPS or localhost. Without them, only calls within one tab are shared.
  const locks = typeof navigator === "undefined" ? undefined : navigator.locks;
  refreshInFlight ??= Promise.resolve(locks ? locks.request("campusaid-session", renew) : renew())
    .catch(() => false)
    .finally(() => {
      refreshInFlight = null;
    });
  return refreshInFlight;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, headers, _retried, ...init } = options;
  const method = (init.method ?? "GET").toUpperCase();
  const finalHeaders = new Headers(headers);
  finalHeaders.set("Accept", "application/json");
  if (body !== undefined && !(body instanceof FormData)) {
    finalHeaders.set("Content-Type", "application/json");
  }
  if (UNSAFE_METHODS.has(method)) {
    const csrf = readCookie(CSRF_COOKIE);
    if (csrf) finalHeaders.set("X-CSRF-Token", csrf);
  }

  const csrfBefore = readCookie(CSRF_COOKIE);
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      credentials: "include",
      ...init,
      method,
      headers: finalHeaders,
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "NETWORK_ERROR", NETWORK_ERROR_MESSAGE);
  }

  if (
    response.status === 401 &&
    !_retried &&
    !NO_REFRESH_PATHS.some((p) => path.startsWith(p)) &&
    (await refreshSession(csrfBefore))
  ) {
    return apiRequest<T>(path, { ...options, _retried: true });
  }

  const payload: unknown =
    response.status === 204 ? undefined : await response.json().catch(() => undefined);

  if (!response.ok && !isErrorBody(payload)) {
    throw new ApiError(response.status, "HTTP_ERROR", "Something went wrong. Please try again.");
  }
  if (!response.ok) {
    const { code, message, details } = (payload as ApiErrorBody).error;
    throw new ApiError(response.status, code, message, details);
  }
  return payload as T;
}

/** Save a protected file. Fetched rather than linked, so an expired session is refreshed. */
export async function downloadFile(path: string, filename: string): Promise<void> {
  const request = () => fetch(`${API_BASE_URL}${path}`, { credentials: "include" });
  const csrfBefore = readCookie(CSRF_COOKIE);
  let response: Response;
  try {
    response = await request();
    if (response.status === 401 && (await refreshSession(csrfBefore))) response = await request();
  } catch {
    throw new ApiError(0, "NETWORK_ERROR", NETWORK_ERROR_MESSAGE);
  }
  if (!response.ok) {
    throw new ApiError(response.status, "DOWNLOAD_FAILED", "The file couldn't be downloaded.");
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

/** Field-level messages from a backend validation (422) or conflict (409) error. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || typeof error.details !== "object" || error.details === null) {
    return {};
  }
  const fields = (error.details as { fields?: unknown }).fields;
  if (Array.isArray(fields)) {
    return Object.fromEntries(
      fields
        .filter(
          (f): f is { field: string; message: string } =>
            typeof f?.field === "string" && typeof f?.message === "string",
        )
        .map((f) => [f.field, f.message.replace(/^Value error, /, "")]),
    );
  }
  if (fields && typeof fields === "object") {
    return Object.fromEntries(
      Object.entries(fields).filter(
        (entry): entry is [string, string] => typeof entry[1] === "string",
      ),
    );
  }
  return {};
}

export const api = {
  get: <T>(path: string, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: "GET" }),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: "POST", body }),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: "PATCH", body }),
  delete: <T>(path: string, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: "DELETE" }),
};

// ---- Endpoint types ----

export type HealthResponse = {
  status: "ok" | "degraded";
  version: string;
  checks: { database: "ok" | "error"; extensions: Record<string, boolean> };
};
