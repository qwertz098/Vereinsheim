// The only way the web app talks to the server: the command routes under /api/v1 (no logic here, conventions §5).
// Error texts come from the server in the reader's language (Accept-Language); the app has its own only for errors
// that never reach the server (offline).
import { currentLocale } from "./i18n";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public args: string[] = [],
    public fields: string[] = [],
    public paths: string[] = [], // the wrong inputs, e.g. "person.phone"
  ) {
    super(message);
  }
}

type Query = Record<string, string | number | boolean | undefined | null | (string | number)[]>;

/** Called when the server says the sign-in is gone (401), except for the sign-in routes themselves. */
const signedOutHandlers: (() => void)[] = [];
export function whenSignedOut(handler: () => void): void {
  signedOutHandlers.push(handler);
}

/** Called with the demo's last reset (header X-Vereinsheim-Demo-Reset) on every answer of a demo server. */
const demoStampHandlers: ((stamp: string) => void)[] = [];
export function whenDemoStamp(handler: (stamp: string) => void): void {
  demoStampHandlers.push(handler);
}

function withQuery(path: string, query?: Query): string {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) value.forEach((v) => params.append(key, String(v)));
    else params.set(key, String(value));
  }
  const text = params.toString();
  return text ? `${path}?${text}` : path;
}

export async function call<T>(method: string, path: string, body?: unknown, query?: Query, keepalive = false): Promise<T> {
  const headers: Record<string, string> = { "Accept-Language": currentLocale() };
  // Every changing request carries this header; the server refuses cookie-signed changes without it (CSRF).
  if (method !== "GET") headers["X-Vereinsheim"] = "1";
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(withQuery(`/api/v1${path}`, query), {
      method,
      headers,
      credentials: "same-origin",
      keepalive,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "offline", "");
  }
  const stamp = response.headers.get("x-vereinsheim-demo-reset");
  if (stamp) demoStampHandlers.forEach((h) => h(stamp));
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    const err = (data ?? {}) as { code?: string; detail?: string; args?: string[]; fields?: string[]; paths?: string[] };
    if (response.status === 401 && !path.startsWith("/auth/")) signedOutHandlers.forEach((h) => h());
    throw new ApiError(response.status, err.code ?? "internal", err.detail ?? "", err.args ?? [], err.fields ?? [], err.paths ?? []);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string, query?: Query) => call<T>("GET", path, undefined, query),
  post: <T>(path: string, body: unknown = {}) => call<T>("POST", path, body),
  /** A POST that still reaches the server when the page is left right after (a link opening another app). */
  postKeepalive: <T>(path: string, body: unknown = {}) => call<T>("POST", path, body, undefined, true),
  patch: <T>(path: string, body: unknown) => call<T>("PATCH", path, body),
  put: <T>(path: string, body: unknown) => call<T>("PUT", path, body),
  del: <T>(path: string) => call<T>("DELETE", path),
};
