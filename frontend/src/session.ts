// The signed-in administrator. The session itself is an HttpOnly cookie the app never sees.
import { ref } from "vue";

import { api, ApiError, whenSignedOut } from "./api";
import { type Locale, LOCALES, setLocale } from "./i18n";

export interface Me {
  id: number;
  login: string;
  name: string;
  email: string;
  language: string;
  disabled: boolean;
  created_at: string;
}

export const me = ref<Me | null>(null);
/** "ok"; "signed-out"; "unreachable" (outside the administration site or network: the server answers 404) */
export const access = ref<"unknown" | "ok" | "signed-out" | "unreachable">("unknown");

whenSignedOut(() => {
  me.value = null;
  access.value = "signed-out";
});

/** The account's language counts at sign-in; after that the switch at the top decides (and saves to the account). */
function useAccountLanguage(user: Me): void {
  if (user.language && user.language in LOCALES) setLocale(user.language as Locale);
}

export async function loadMe(): Promise<Me | null> {
  try {
    me.value = await api.get<Me>("/me");
    access.value = "ok";
  } catch (err) {
    me.value = null;
    access.value = err instanceof ApiError && err.status === 404 ? "unreachable" : "signed-out";
  }
  return me.value;
}

export async function signIn(login: string, password: string): Promise<void> {
  const user = await api.post<Me>("/auth/login", { login, password });
  me.value = user;
  access.value = "ok";
  useAccountLanguage(user);
}

export async function setUp(login: string, name: string, password: string): Promise<void> {
  me.value = await api.post<Me>("/auth/setup", { login, name, password });
  access.value = "ok";
}

export async function signOut(): Promise<void> {
  try {
    await api.post("/auth/logout");
  } finally {
    me.value = null;
    access.value = "signed-out";
  }
}

export async function chooseLanguage(locale: Locale): Promise<void> {
  setLocale(locale);
  if (me.value && me.value.language !== locale) {
    me.value = await api.patch<Me>("/me", { language: locale });
  }
}
