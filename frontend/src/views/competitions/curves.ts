// A person's results as lines over time (ResultCurve.vue): what can be drawn, the best point, the axis texts.
import type { Point } from "../../components/LineChart.vue";
import { formatValue } from "./labels";
import type { Entry } from "./types";

export type Measured = Pick<Entry, "discipline_id" | "discipline_name" | "measure" | "unit" | "better" | "state" | "value" | "result"> & { start_date: string; event_name: string; via_team: boolean };
export interface Curve { id: number; name: string; measure: string; unit: string; better: string; points: Point[] }

/** One line per discipline with at least two own measured results, the one with most results first. A team's result is
 * not the person's own. */
export function curves(items: Measured[]): Curve[] {
  const out = new Map<number, Curve>();
  for (const i of items) {
    if (i.discipline_id === null || i.value === null || i.state !== "started" || i.via_team) continue;
    const c = out.get(i.discipline_id) ?? { id: i.discipline_id, name: i.discipline_name, measure: i.measure, unit: i.unit, better: i.better, points: [] };
    c.points.push({ day: i.start_date, value: i.value, text: [i.result, i.unit].filter(Boolean).join(" "), title: i.event_name });
    out.set(i.discipline_id, c);
  }
  const found = [...out.values()].filter((c) => c.points.length > 1);
  // stable: results of one day keep the order they came in
  for (const c of found) c.points = c.points.toReversed().toSorted((a, b) => a.day.localeCompare(b.day));
  return found.toSorted((a, b) => b.points.length - a.points.length || a.name.localeCompare(b.name));
}

/** The index of the best result, the earliest of equals. */
export function bestOf(c: Curve): number {
  return c.points.reduce((best, p, i) => {
    const b = c.points[best]?.value ?? p.value;
    return (c.better === "lower" ? p.value < b : p.value > b) ? i : best;
  }, 0);
}

/** A grid line's text with only the decimals its step needs. */
export function tickText(value: number, measure: string, step: number, locale: string): string {
  const decimals = step % 1000 === 0 ? 0 : step % 100 === 0 ? 1 : step % 10 === 0 ? 2 : 3;
  return formatValue(value, measure, decimals, locale);
}
