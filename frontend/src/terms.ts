// The club's terms (terms of use, privacy notice, imprint) for the footers of public pages: loaded once per page.
import { reactive } from "vue";

import { api } from "./api";

export interface PublicDoc {
  doc: "terms" | "privacy" | "imprint";
  mode: "text" | "link";
  url: string;
  version: number;
  updated_at: string;
  titles: Record<string, string>;
}

export const terms = reactive<{ items: PublicDoc[]; loaded: boolean }>({ items: [], loaded: false });
let loading: Promise<void> | null = null;

export function loadTerms(): Promise<void> {
  loading ??= api
    .get<{ items: PublicDoc[] }>("/public/club/terms")
    .then((out) => {
      terms.items = Array.isArray(out?.items) ? out.items : [];
      terms.loaded = true;
    })
    .catch(() => {
      loading = null; // try again on the next page
    });
  return loading;
}

/** Where a document opens: its page on this site, or the club's link (https:// or a path of this site). */
export function termsHref(d: Pick<PublicDoc, "doc" | "mode" | "url">): string {
  return d.mode === "link" ? d.url : `/terms/${d.doc}`;
}
