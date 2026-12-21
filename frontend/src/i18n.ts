// All UI text goes through vue-i18n (conventions §1): English base, German complete (scripts/check-i18n.mjs).
// Another language = one more file in locales/ and one line in LOCALES.
import { createI18n } from "vue-i18n";

import de from "./locales/de.json";
import deDu from "./locales/de-du.json";
import en from "./locales/en.json";

export const LOCALES = { en: "English", de: "Deutsch" } as const;
export type Locale = keyof typeof LOCALES;
const STORE_KEY = "vh-locale";

function isLocale(value: string | null | undefined): value is Locale {
  return !!value && value in LOCALES;
}

function readStored(): string | null {
  try {
    return localStorage.getItem(STORE_KEY);
  } catch {
    return null;
  }
}

function initialLocale(): Locale {
  const stored = readStored();
  if (isLocale(stored)) return stored;
  for (const lang of navigator.languages ?? [navigator.language]) {
    const short = lang.toLowerCase().split("-")[0];
    if (isLocale(short)) return short;
  }
  return "en";
}

export const i18n = createI18n({
  legacy: false,
  locale: initialLocale(),
  fallbackLocale: "en",
  messages: { en, de },
  datetimeFormats: {
    en: { date: { year: "numeric", month: "2-digit", day: "2-digit" }, datetime: { dateStyle: "medium", timeStyle: "short" } },
    de: { date: { year: "numeric", month: "2-digit", day: "2-digit" }, datetime: { dateStyle: "medium", timeStyle: "short" } },
  },
  numberFormats: {
    // money: money.ts (the club's currency, not a fixed one)
    en: { percent: { style: "percent", maximumFractionDigits: 1 } },
    de: { percent: { style: "percent", maximumFractionDigits: 1 } },
  },
});

type Messages = { [key: string]: string | Messages };

function merged(base: Messages, over: Messages): Messages {
  const out: Messages = { ...base };
  for (const [key, value] of Object.entries(over)) {
    const below = out[key];
    out[key] = typeof value === "object" && typeof below === "object" ? merged(below, value) : value;
  }
  return out;
}

export type AddressForm = "sie" | "du";
let addressForm: AddressForm = "sie";

/** How the German texts for members address them (the club's setting, sent with its look): formal texts are in
 * de.json, the informal variants in de-du.json, merged over them for "du". English is not affected. */
export function setAddressForm(form: AddressForm): void {
  if (form === addressForm) return;
  addressForm = form;
  i18n.global.setLocaleMessage("de", (form === "du" ? merged(de as Messages, deDu as Messages) : de) as typeof de);
}

export function currentLocale(): Locale {
  return i18n.global.locale.value as Locale;
}

export function setLocale(locale: Locale): void {
  i18n.global.locale.value = locale;
  document.documentElement.lang = locale;
  try {
    localStorage.setItem(STORE_KEY, locale);
  } catch {
    // private mode: the choice lasts for this page only
  }
}

/** The text for an error: the server's own text (already in the reader's language), else the app's text for errors
 * that never reached the server, else a general one. */
export function errorText(err: unknown): string {
  const t = i18n.global.t;
  if (err && typeof err === "object" && "code" in err) {
    const e = err as { code: string; message?: string; args?: string[] };
    if (e.message) return e.message;
    const key = `errors.${e.code}`;
    if (i18n.global.te(key)) return t(key, e.args ?? []);
  }
  return t("errors.internal");
}
