// The club's colours (club_look) become the accent of every page: portal, attendance lists, administration.
import { reactive } from "vue";

import { api } from "./api";

export interface ClubLook {
  name: string;
  short_name: string;
  primary: string;
  accent: string;
  logo: string;
}

export const look = reactive<ClubLook>({ name: "", short_name: "", primary: "#1f6fd1", accent: "#e0a24a", logo: "" });

function rgb(hex: string): [number, number, number] {
  const n = Number.parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** Black or white, whichever reads better on the colour (WCAG relative luminance). */
export function onColour(hex: string): string {
  const lin = rgb(hex).map((c) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  const lum = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
  return lum > 0.179 ? "#000000" : "#ffffff";
}

export function applyLook(value: ClubLook): void {
  Object.assign(look, value);
  const root = document.documentElement.style;
  const [r, g, b] = rgb(value.primary);
  root.setProperty("--accent", value.primary);
  root.setProperty("--accent-soft", `rgba(${r}, ${g}, ${b}, 0.12)`);
  root.setProperty("--on-accent", onColour(value.primary));
  root.setProperty("--club-accent", value.accent);
  document.title = value.short_name || value.name;
}

export async function loadLook(): Promise<void> {
  try {
    applyLook(await api.get<ClubLook>("/public/club/look"));
  } catch {
    // the defaults stay; the page still works
  }
}
