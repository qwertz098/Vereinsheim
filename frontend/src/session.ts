// The signed-in administrator. The session itself is an HttpOnly cookie the app never sees.
import { ref } from "vue";

import { api, ApiError } from "./api";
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
/** "ok" | "signed-out" | "unreachable" (outside the administration networks: the server answers 404) */
export const access = ref<"unknown" | "ok" | "signed-out" | "unreachable">("unknown");

export function adopt(user: Me): void {
  me.value = user;
  access.value = "ok";
  if (user.language && user.language in LOCALES) setLocale(user.language as Locale);
}

export async function loadMe(): Promise<Me | null> {
  try {
    adopt(await api.get<Me>("/me"));
  } catch (err) {
    me.value = null;
    access.value = err instanceof ApiError && err.status === 404 ? "unreachable" : "signed-out";
  }
  return me.value;
}

export async function signIn(login: string, password: string): Promise<void> {
  adopt(await api.post<Me>("/auth/login", { login, password }));
}

export async function signOut(): Promise<void> {
  try {
    await api.post("/auth/logout");
  } finally {
    me.value = null;
    access.value = "signed-out";
  }
}
