// The club's colours (club_look) become the accent of every page: portal, attendance lists, administration.
import { reactive } from "vue";

import { api } from "./api";
import { applyIcons } from "./brand";

export interface ClubLook {
  name: string;
  short_name: string;
  primary: string;
  accent: string;
  logo_url: string;
  admin_url: string;
  timezone: string;
  public_url: string;
}

export const look = reactive<ClubLook>({
  name: "",
  short_name: "",
  primary: "#1f6fd1",
  accent: "#e0a24a",
  logo_url: "",
  admin_url: "",
  timezone: "Europe/Berlin",
  public_url: "",
});

/** Where people outside open links: VH_PUBLIC_URL, else this host without the administration's port (whatever port
 * VH_ADMIN_PORT gave it); the public site answers on the standard port. */
export function publicBase(): string {
  return look.public_url || `${window.location.protocol}//${window.location.hostname}`;
}

type Rgb = [number, number, number];

function rgb(colour: string): Rgb {
  const n = Number.parseInt(colour.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function hex([r, g, b]: Rgb): string {
  return `#${[r, g, b].map((c) => Math.round(c).toString(16).padStart(2, "0")).join("")}`;
}

function luminance(c: Rgb): number {
  const lin = c.map((v) => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  }) as Rgb;
  return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
}

export function contrast(a: string, b: string): number {
  const [x, y] = [luminance(rgb(a)), luminance(rgb(b))].toSorted((p, q) => q - p) as [number, number];
  return (x + 0.05) / (y + 0.05);
}

/** Black or white, whichever reads better on the colour (WCAG relative luminance). */
export function onColour(colour: string): string {
  return luminance(rgb(colour)) > 0.179 ? "#000000" : "#ffffff";
}

/** The colour, moved toward `text` until it reaches 4.5:1 against `background` (links, focus rings, lines). */
export function readable(colour: string, background: string, text: string): string {
  const [from, to] = [rgb(colour), rgb(text)];
  for (let step = 0; step <= 20; step += 1) {
    const mixed = hex(from.map((c, i) => c + ((to[i] as number) - c) * (step / 20)) as Rgb);
    if (contrast(mixed, background) >= 4.5) return mixed;
  }
  return text;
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
  paint();
  applyIcons(look);
  document.title = value.short_name || value.name || "Vereinsheim";
}

export async function loadLook(): Promise<ClubLook> {
  try {
    applyLook(await api.get<ClubLook>("/public/club/look"));
  } catch {
    // the defaults stay; the page still works
  }
  return look;
}
