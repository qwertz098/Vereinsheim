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
  roles: Role[];
  /** what this sign-in may (only in /me); the server checks every call anyway */
  rights?: string[];
}

/** Fixed roles (backend app/roles.py), in the order they are shown. */
export const ROLES = ["board", "treasurer", "members", "messages", "homepage", "pettycash", "secretary", "facilities", "childprotection", "backup"] as const;
export type Role = (typeof ROLES)[number];

export const me = ref<Me | null>(null);

/** Whether the signed-in account may use what needs `right` (backend app/roles.py: club, members.read, members,
 * members.delete, bank, fees, messages, backup, exports, exports.iban, statistics, pettycash, pettycash.all, coachpay, competitions, donations,
 * training, workhours, workhours.charge, honours, honours.birthdays, assembly, assembly.minutes, facilities,
 * qualifications, qualifications.certificates). Only to hide what would be refused; the server decides. */
export function can(right: string): boolean {
  return right === "any" || (me.value?.rights ?? []).includes(right);
}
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
  useAccountLanguage(user);
  await loadMe(); // with the rights of this sign-in
}

export async function setUp(login: string, name: string, password: string): Promise<void> {
  await api.post<Me>("/auth/setup", { login, name, password });
  await loadMe();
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
