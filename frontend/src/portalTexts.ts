// The portal's own texts (intro and thanks of the sign-up and confirmation pages): the club's own words or the
// defaults in its address form, made by the server in every language (club_portal_texts), so switching the
// language needs no new request. HTML, made safe on the server from Markdown (backend/app/richtext.py).
import { reactive } from "vue";

import { api } from "./api";
import { currentLocale } from "./i18n";

const state = reactive<{ texts: Record<string, Record<string, string>>; loaded: boolean }>({ texts: {}, loaded: false });

export async function loadPortalTexts(): Promise<void> {
  if (state.loaded) return;
  try {
    const out = await api.get<{ html: Record<string, Record<string, string>> }>("/public/club/texts");
    state.texts = out?.html ?? {};
    state.loaded = true;
  } catch {
    // the page works without them
  }
}

/** The text's HTML in the reader's language (else English, else ""). Reactive: re-renders when texts or language change. */
export function portalHtml(code: string): string {
  const texts = state.texts[code] ?? {};
  return texts[currentLocale()] ?? texts.en ?? "";
}
