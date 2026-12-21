// The coach's link (/coach#<token>): one link per coach for the attendance lists, address book, messages,
// statistics and the website. Unlike the other personal links, the token is kept in this browser's localStorage:
// the coach saves the page as an app on the phone, and an installed app starts at /coach without the address's
// fragment (decisions 2026-12-21). The fragment is taken out of the visible address at once. The PIN, if the link has
// one, is kept for this tab only (sessionStorage): an app started anew asks for it again.
import type { Router } from "vue-router";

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

/** The token of this browser's coach link; a link opened now replaces a stored one (and its PIN and queue). */
export function coachToken(router: Router): string {
  const fromAddress = window.location.hash.slice(1);
  if (fromAddress) {
    const before = local()?.getItem(TOKEN);
    if (before && before !== fromAddress) {
      session()?.removeItem(PIN);
      void clearQueue();
    }
    local()?.setItem(TOKEN, fromAddress);
    void router.replace({ hash: "" });
    return fromAddress;
  }
  return local()?.getItem(TOKEN) ?? "";
}

export function coachPin(): string {
  return session()?.getItem(PIN) ?? "";
}

export function rememberPin(pin: string): void {
  if (pin) session()?.setItem(PIN, pin);
  else session()?.removeItem(PIN);
}

/** Forget the link on this device: token, PIN and unsent entries. */
export async function forgetCoach(): Promise<void> {
  local()?.removeItem(TOKEN);
  session()?.removeItem(PIN);
  await clearQueue();
}

/** The service worker of the installed app (scope /coach): it keeps the app shell only (public/coach-sw.js). */
export function registerCoachWorker(): void {
  if (!("serviceWorker" in navigator) || import.meta.env.DEV) return;
  navigator.serviceWorker.register("/coach-sw.js", { scope: "/coach" }).catch(() => {
    // without it the page works the same, it only does not start offline
  });
}
