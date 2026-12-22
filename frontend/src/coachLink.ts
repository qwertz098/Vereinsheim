// The coach's link (/coach#<token>): one link per coach for the attendance lists, address book, messages,
// statistics and the website. Unlike the other personal links, the token is kept in this browser's localStorage:
// the coach saves the page as an app on the phone, and an installed app starts at /coach without the address's
// fragment (decisions 2026-12-21). The fragment is taken out of the visible address at once. The PIN, if the link has
// one, is kept for this tab only (sessionStorage): an app started anew asks for it again.
//
// What is stored changes only when it is safe (review of the attendance lists, finding 2): a link opened from the
// address is stored only after the server took it (`openCoach`), and it replaces a different stored link that still
// works only when the coach says so. A stored link the server does not take now (blocked, the role paused, the club
// switched a module off) stays: it may work again. Only "Remove from this device" removes it (`forgetCoach`), with the
// PIN, the unsent entries, the service worker and its cache.

import { clearQueue } from "./coachQueue";

const TOKEN = "vh-coach-link";
const PIN = "vh-coach-pin";

function local(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function session(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

/** The token in the address's fragment ("" if none), taken out of the visible address at once. Stores nothing. */
export function addressToken(): string {
  const token = window.location.hash.slice(1);
  if (token) window.history.replaceState(window.history.state, "", window.location.pathname + window.location.search);
  return token;
}

export function storedToken(): string {
  return local()?.getItem(TOKEN) ?? "";
}

export function coachPin(): string {
  return session()?.getItem(PIN) ?? "";
}

export function rememberPin(pin: string): void {
  if (pin) session()?.setItem(PIN, pin);
  else session()?.removeItem(PIN);
}

/** Keep `token` (and its PIN for this tab) as this device's link. */
export function storeLink(token: string, pin: string): void {
  local()?.setItem(TOKEN, token);
  rememberPin(pin);
}

export interface Auth {
  token: string;
  pin: string;
}

/** What opening the coach page found. */
export type Opened<S> =
  | { state: "none" } // no link on this device and none in the address
  | { state: "ready"; auth: Auth; start: S } // the link works (a new one is stored now)
  | { state: "pin"; auth: Auth; error: unknown } // the link wants its PIN (a new one is stored once it is right)
  | { state: "ask"; auth: Auth; start: S } // a new working link, and a different stored one that works too
  | { state: "newInvalid"; stored: boolean } // the opened link does not work; a stored one stays
  | { state: "unavailable" } // the stored link does not work at the moment; it stays
  | { state: "failed"; auth: Auth; error: unknown }; // no network, a busy server, a locked link: nothing changes

/** Open the coach page with `candidate` (a token from the address, "" if none) or the stored link. `start` calls
 * coach_start; `statusOf` reads an error's HTTP status (null: not an answer of the server). */
export async function openCoach<S>(
  candidate: string,
  pin: string,
  start: (auth: Auth) => Promise<S>,
  statusOf: (err: unknown) => number | null,
): Promise<Opened<S>> {
  const stored = storedToken();
  const fresh = candidate && candidate !== stored ? candidate : "";
  const auth: Auth = { token: fresh || stored, pin: fresh ? pin : pin || coachPin() };
  if (!auth.token) return { state: "none" };
  let started: S;
  try {
    started = await start(auth);
  } catch (err) {
    const status = statusOf(err);
    if (status === 401) return { state: "pin", auth, error: err };
    if (status === 404) return fresh ? { state: "newInvalid", stored: Boolean(stored) } : { state: "unavailable" };
    return { state: "failed", auth, error: err };
  }
  if (!fresh) {
    if (auth.pin) rememberPin(auth.pin);
    return { state: "ready", auth, start: started };
  }
  if (stored) {
    try {
      await start({ token: stored, pin: coachPin() });
      return { state: "ask", auth, start: started }; // both work: the coach decides
    } catch (err) {
      if (statusOf(err) !== 404) return { state: "ask", auth, start: started }; // may work (PIN, network): ask
    }
  }
  storeLink(fresh, auth.pin);
  return { state: "ready", auth, start: started };
}

/** Forget the link on this device: token, PIN, unsent entries, and the installed app's service worker and cache. */
export async function forgetCoach(): Promise<void> {
  local()?.removeItem(TOKEN);
  session()?.removeItem(PIN);
  await clearQueue();
  try {
    if ("serviceWorker" in navigator) {
      for (const reg of await navigator.serviceWorker.getRegistrations()) {
        if (new URL(reg.scope).pathname.startsWith("/coach")) await reg.unregister();
      }
    }
    if ("caches" in window) {
      for (const key of await caches.keys()) if (key.startsWith("vh-coach")) await caches.delete(key);
    }
  } catch {
    // without a service worker there is nothing to remove
  }
}

/** The service worker of the installed app (scope /coach): it keeps the app shell only (public/coach-sw.js). */
export function registerCoachWorker(): void {
  if (!("serviceWorker" in navigator) || import.meta.env.DEV) return;
  // a page that no worker serves yet (the first visit) was loaded past it: the worker keeps the shell when asked
  const first = !navigator.serviceWorker.controller;
  navigator.serviceWorker.register("/coach-sw.js", { scope: "/coach" }).then(async () => {
    if (!first) return;
    const ready = await navigator.serviceWorker.ready;
    const paths = performance.getEntriesByType("resource").map((e) => new URL(e.name, location.origin))
      .filter((u) => u.origin === location.origin).map((u) => u.pathname);
    ready.active?.postMessage({ type: "keep-shell", paths: [...new Set(paths)] });
  }).catch(() => {
    // without it the page works the same, it only does not start offline
  });
}
