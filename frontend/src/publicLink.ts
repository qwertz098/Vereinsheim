// Personal links (/join#<token>, /consent#<token>): the token comes in the address's fragment, which browsers never
// send to a server. It is taken from the address at once (so it is not on screen or in a screenshot) and kept for this
// browser tab only (sessionStorage), so a reload, or a phone that drops the tab while the parent looks up the IBAN,
// does not lose it. A draft of the form is kept the same way until it is sent.
import type { Router } from "vue-router";

function store(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null; // storage blocked (private mode in some browsers): the page still works without reloads
  }
}

/** The token of this tab's link of `kind`; takes it out of the visible address. */
export function linkToken(kind: string, router: Router): string {
  const fromAddress = window.location.hash.slice(1);
  const key = `vh-link-${kind}`;
  if (fromAddress) {
    store()?.setItem(key, fromAddress);
    void router.replace({ hash: "" });
    return fromAddress;
  }
  return store()?.getItem(key) ?? "";
}

/** Forget the token and the draft (after sending, or when the link is no longer valid). */
export function forgetLink(kind: string): void {
  store()?.removeItem(`vh-link-${kind}`);
  store()?.removeItem(`vh-draft-${kind}`);
}

export function loadDraft<T>(kind: string): T | null {
  try {
    const raw = store()?.getItem(`vh-draft-${kind}`);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

export function saveDraft(kind: string, draft: unknown): void {
  try {
    store()?.setItem(`vh-draft-${kind}`, JSON.stringify(draft));
  } catch {
    // full or blocked: the draft is a convenience only
  }
}

/** Shapes the server checks, for the browser to check first (same patterns as the server). */
export const PHONE_PATTERN = "[0-9+\\(\\)\\/ .\\-]*"; // escaped for the "v" flag browsers use for pattern=
export const EMAIL_PATTERN = "[^@\\s]+@[^@\\s]+\\.[^@\\s]+";
