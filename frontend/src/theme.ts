// The club's colours (club_look) become the accent of every page: portal, attendance lists, administration.
import { reactive } from "vue";

import { api } from "./api";
import { type AddressForm, setAddressForm, setDesktop } from "./i18n";
import { applyIcons, DEFAULT_ACCENT, DEFAULT_NAME, DEFAULT_PRIMARY } from "./brand";
import { onColour, readable, rgb } from "./colour";

export interface ClubLook {
  name: string;
  short_name: string;
  primary: string;
  accent: string;
  logo_url: string;
  icon_url: string;
  mark_url: string;
  admin_url: string;
  timezone: string;
  public_url: string;
  demo?: boolean;
  /** the desktop app: one computer, one account, no pages that others open from outside */
  local?: boolean;
  /** the club has a members' area (/my, module "memberarea"): public pages link to it */
  member_area?: boolean;
  /** the club's currency (ISO 4217) and its digits: amounts from the server are integers in that unit */
  currency: string;
  minor_units: number;
  /** the club collects fees by SEPA direct debit (euro and the fee setting) */
  sepa: boolean;
  /** how German texts for members address them */
  address: AddressForm;
}

export const look = reactive<ClubLook>({
  name: "",
  short_name: "",
  primary: DEFAULT_PRIMARY,
  accent: DEFAULT_ACCENT,
  logo_url: "",
  icon_url: "",
  mark_url: "",
  admin_url: "",
  timezone: "Europe/Berlin",
  public_url: "",
  demo: false,
  local: false,
  member_area: false,
  currency: "EUR",
  minor_units: 2,
  sepa: true,
  address: "sie",
});

/** The name shown in headers and the tab: the short name, else the name, else Vereinsheim. */
export function shownName(value: Pick<ClubLook, "name" | "short_name"> = look): string {
  return value.short_name || value.name || DEFAULT_NAME;
}

/** The full name, for public pages. */
export function fullName(value: Pick<ClubLook, "name"> = look): string {
  return value.name || DEFAULT_NAME;
}

/** Name and logo are still Vereinsheim's own (the "Made with Vereinsheim" line is then left out). */
export function isVereinsheim(value: Pick<ClubLook, "name" | "logo_url"> = look): boolean {
  return !value.logo_url && (!value.name || value.name === DEFAULT_NAME);
}

/** Where people outside open links: VH_PUBLIC_URL, else this host without the administration's port (whatever port
 * VH_ADMIN_PORT gave it); the public site answers on the standard port. */
export function publicBase(): string {
  return look.public_url || `${window.location.protocol}//${window.location.hostname}`;
}

const dark = window.matchMedia?.("(prefers-color-scheme: dark)");

function paint(): void {
  const root = document.documentElement.style;
  const isDark = dark?.matches ?? false;
  const [panel, fg] = isDark ? ["#1b212b", "#e3e8ef"] : ["#ffffff", "#1b2330"];
  const [r, g, b] = rgb(look.primary);
  root.setProperty("--accent", look.primary);
  root.setProperty("--accent-soft", `rgba(${r}, ${g}, ${b}, ${isDark ? 0.2 : 0.12})`);
  root.setProperty("--on-accent", onColour(look.primary));
  root.setProperty("--accent-text", readable(look.primary, panel, fg));
  root.setProperty("--club-accent", look.accent);
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", look.primary);
}

dark?.addEventListener("change", paint);

export function applyLook(value: ClubLook): void {
  Object.assign(look, value);
  setAddressForm(look.address === "du" ? "du" : "sie");
  void setDesktop(!!look.local).catch(() => undefined);
  paint();
  applyIcons(look);
  document.title = shownName(look);
}

export async function loadLook(): Promise<ClubLook> {
  try {
    applyLook(await api.get<ClubLook>("/public/club/look"));
  } catch {
    // the defaults stay; the page still works
  }
  return look;
}
