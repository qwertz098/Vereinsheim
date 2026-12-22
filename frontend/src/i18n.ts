// All UI text goes through vue-i18n (conventions §1): English base, German complete (scripts/check-i18n.mjs).
// Another language = one more file in locales/ and one line in LOCALES and LOADERS. Only the language in use is loaded,
// each as a file of its own beside the entry script (scripts/check-bundle.mjs keeps it so); English is loaded besides
// when another language lacks a text.
import { createI18n } from "vue-i18n";

export const LOCALES = { en: "English", de: "Deutsch" } as const;
export type Locale = keyof typeof LOCALES;
type Texts = typeof import("./locales/en.json");
type Messages = { [key: string]: string | Messages };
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
  messages: {} as Record<Locale, Texts>, // loadLocale
  missing: () => {
    void loadLocale("en").catch(() => undefined); // shown as soon as it is there (the messages are reactive)
  },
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
let desktop = false;
/** What was loaded of each language, its parts laid over each other in this order (`put`). */
const parts: Partial<Record<Locale, { texts: Messages; informal?: Messages; desktop?: Messages }>> = {};

function put(locale: Locale): void {
  const p = parts[locale];
  if (!p) return; // not loaded: loadLocale puts it in the form chosen by then
  let texts = p.texts;
  if (addressForm === "du" && p.informal) texts = merged(texts, p.informal);
  if (desktop && p.desktop) texts = merged(texts, p.desktop);
  i18n.global.setLocaleMessage(locale, texts as Texts);
}

/** How the German texts for members address them (the club's setting, sent with its look): formal texts are in
 * de.json, the informal variants in de-du.json, merged over them for "du". English is not affected. */
export function setAddressForm(form: AddressForm): void {
  if (form === addressForm) return;
  addressForm = form;
  put("de");
}

const DESKTOP: Record<Locale, () => Promise<{ default: Messages }>> = {
  en: () => import("./locales/en-desktop.json"),
  de: () => import("./locales/de-desktop.json"),
};
async function loadDesktop(locale: Locale): Promise<void> {
  const p = parts[locale];
  if (!desktop || !p || p.desktop) return;
  p.desktop = (await DESKTOP[locale]()).default;
  put(locale);
}

/** The desktop app: where a text speaks of a server, of links or of accounts, <language>-desktop.json says it
 * otherwise. What did not load is asked for again the next time. */
export async function setDesktop(on: boolean): Promise<void> {
  const loaded = Object.keys(parts) as Locale[];
  if (on !== desktop) {
    desktop = on;
    loaded.forEach(put);
  }
  await Promise.all(loaded.map(loadDesktop));
}

const LOADERS: Record<Locale, () => Promise<void>> = {
  en: async () => void (parts.en = { texts: (await import("./locales/en.json")).default }),
  de: async () => {
    const [formal, informal] = await Promise.all([import("./locales/de.json"), import("./locales/de-du.json")]);
    parts.de = { texts: formal.default, informal: informal.default };
  },
};
const loading = new Map<Locale, Promise<void>>();

/** Load a language's texts, once; a load that failed can be tried again. */
export function loadLocale(locale: Locale): Promise<void> {
  let load = loading.get(locale);
  if (!load) {
    load = LOADERS[locale]().then(async () => {
      put(locale);
      await loadDesktop(locale).catch(() => undefined); // the general texts are there
    });
    loading.set(locale, load);
    load.catch(() => loading.delete(locale));
  }
  return load;
}

export function currentLocale(): Locale {
  return i18n.global.locale.value as Locale;
}

let wanted: Locale | null = null; // the last language chosen: a slower earlier choice does not win

/** Switch the language; without a connection to load its texts the language stays as it is. */
export async function setLocale(locale: Locale): Promise<void> {
  wanted = locale;
  try {
    await loadLocale(locale);
  } catch {
    return;
  }
  if (wanted !== locale) return;
  i18n.global.locale.value = locale;
  document.documentElement.lang = locale;
  try {
    localStorage.setItem(STORE_KEY, locale);
  } catch {
    // private mode: the choice lasts for this page only
  }
}

/** The texts of the language the app starts in; English when they do not load. */
export async function startLocale(): Promise<void> {
  try {
    await loadLocale(currentLocale());
  } catch {
    await loadLocale("en").then(() => (i18n.global.locale.value = "en")).catch(() => undefined);
  }
  document.documentElement.lang = currentLocale();
}

/** The text for an error: the server's own text (already in the reader's language), else the app's text for errors
 * that never reached the server, else a general one. */
export function errorText(err: unknown): string {
  const t = i18n.global.t;
  if (err && typeof err === "object" && "code" in err) {
    const e = err as { code: string; message?: string; args?: string[] };
    // the server knows a module only by its key; its name is a text of the app (Settings › Modules)
    const name = e.code === "module_off" ? `modules.${e.args?.[0]}.name` : "";
    if (name && i18n.global.te(name)) return t("errors.module_off", [t(name)]);
    if (e.message) return e.message;
    const key = `errors.${e.code}`;
    if (i18n.global.te(key)) return t(key, e.args ?? []);
  }
  return t("errors.internal");
}
