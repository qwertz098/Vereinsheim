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

/** Called after every change the server accepted, with its path (a guided procedure looks again at how far its steps
 * are). Returns how to stop. */
const changeHandlers = new Set<(path: string) => void>();
export function whenChanged(handler: (path: string) => void): () => void {
  changeHandlers.add(handler);
  return () => void changeHandlers.delete(handler);
}

/** A background job changed something: the same as after a change the page asked for itself. */
export function tellChanged(path: string): void {
  changeHandlers.forEach((h) => h(path));
}

/** The same for the members' area, whose sign-in is another one (/public/my, views/my/MyApp.vue). */
const memberSignedOutHandlers: (() => void)[] = [];
export function whenMemberSignedOut(handler: () => void): void {
  memberSignedOutHandlers.push(handler);
}
function signedOut(path: string): void {
  if (path.startsWith("/auth/")) return;
  (path.startsWith("/public/") ? memberSignedOutHandlers : signedOutHandlers).forEach((h) => h());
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
    if (response.status === 401) signedOut(path);
    throw new ApiError(response.status, err.code ?? "internal", err.detail ?? "", err.args ?? [], err.fields ?? [], err.paths ?? []);
  }
  if (method !== "GET") tellChanged(path);
  return data as T;
}

export const api = {
  get: <T>(path: string, query?: Query) => call<T>("GET", path, undefined, query),
  post: <T>(path: string, body: unknown = {}) => call<T>("POST", path, body),
  /** A POST that still reaches the server when the page is left right after (a link opening another app). */
  postKeepalive: <T>(path: string, body: unknown = {}) => call<T>("POST", path, body, undefined, true),
  patch: <T>(path: string, body: unknown) => call<T>("PATCH", path, body),
  put: <T>(path: string, body: unknown) => call<T>("PUT", path, body),
  del: <T>(path: string, body?: unknown) => call<T>("DELETE", path, body),
};

export interface FetchedFile {
  blob: Blob;
  name: string;
}

/** Fetch a file from a command route, with `body` by POST (in the app's language, unlike a plain link, which would send the browser's
 * own Accept-Language). Errors come as ApiError like every other call. */
export async function fetchFile(path: string, query?: Query, body?: unknown): Promise<FetchedFile> {
  let response: Response;
  try {
    response = await fetch(withQuery(`/api/v1${path}`, query), {
      ...(body === undefined ? {} : { method: "POST", body: JSON.stringify(body) }),
      headers: { "Accept-Language": currentLocale(), ...(body === undefined ? {} : { "Content-Type": "application/json", "X-Vereinsheim": "1" }) },
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(0, "offline", "");
  }
  if (!response.ok) {
    const err = ((await response.json().catch(() => null)) ?? {}) as { code?: string; detail?: string; args?: string[] };
    if (response.status === 401) signedOut(path);
    throw new ApiError(response.status, err.code ?? "internal", err.detail ?? "", err.args ?? []);
  }
  const name = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(response.headers.get("Content-Disposition") ?? "")?.[1];
  return { blob: await response.blob(), name: name ? decodeURIComponent(name) : "download" };
}

/** Let the browser save a fetched file (call it from a click: browsers allow downloads on a user's gesture). */
export function saveFile(file: FetchedFile): void {
  const url = URL.createObjectURL(file.blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = file.name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** Fetch a file and save it at once (files that can be fetched again, e.g. statistics). */
export async function download(path: string, query?: Query): Promise<void> {
  saveFile(await fetchFile(path, query));
}
