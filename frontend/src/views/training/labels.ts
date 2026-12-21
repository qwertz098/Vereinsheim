// Categories, phases and intensities: the shipped keys in the reader's language, the club's own names as they are;
// days of a week; minutes as text.
import { CATEGORIES, PHASES } from "./types";

type T = (key: string) => string;

export function categoryLabel(t: T, value: string): string {
  if (!value) return t("training.other");
  return CATEGORIES.includes(value) ? t(`training.categories.${value}`) : value;
}

export function phaseLabel(t: T, value: string): string {
  if (!value) return t("training.other");
  return PHASES.includes(value) ? t(`training.phases.${value}`) : value;
}

/** 0 Monday … 6 Sunday as the language names it. */
export function weekdayName(weekday: number, locale: string): string {
  return new Intl.DateTimeFormat(locale, { weekday: "long", timeZone: "UTC" }).format(new Date(Date.UTC(2024, 0, 1 + weekday)));
}

/** The Monday of the week of a day ("2026-12-24" → "2026-12-21"), and days added to a day. */
export function monday(day: string): string {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7));
  return d.toISOString().slice(0, 10);
}

export function addDays(day: string, n: number): string {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

/** Items in their phases, in the order of the settings (phases not in the settings after them). */
export function byPhase<I extends { phase: string }>(items: I[], phases: string[]): { phase: string; items: I[] }[] {
  const order = [...phases, ...items.map((i) => i.phase).filter((p) => !phases.includes(p))];
  return [...new Set(order)].map((phase) => ({ phase, items: items.filter((i) => i.phase === phase) })).filter((g) => g.items.length);
}
