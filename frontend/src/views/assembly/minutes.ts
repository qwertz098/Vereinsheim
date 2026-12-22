// The texts of the minutes as the page holds them, and what a save sends: only what was changed here, so that a page
// open for longer does not put back what somebody else recorded meanwhile (a wording with a vote on another device).
import { changed } from "../../composables";
import type { Meeting } from "./types";

export interface ItemTexts {
  notes: string;
  resolution: string;
}
export interface MinutesTexts {
  chair_name: string;
  taker_name: string;
  intro: string;
  end: string;
  items: Record<number, ItemTexts>;
}
export type MinutesChange = Partial<Omit<MinutesTexts, "items">> & { items: ({ id: number } & Partial<ItemTexts>)[] };

export const textsOf = (m: Meeting): MinutesTexts => ({
  chair_name: m.chair_name, taker_name: m.taker_name, intro: m.minutes_intro, end: m.minutes_end,
  items: Object.fromEntries(m.items.map((i) => [i.id, { notes: i.notes, resolution: i.resolution }])),
});

export function minutesChange(before: MinutesTexts, now: MinutesTexts): MinutesChange {
  const { items: old, ...head } = before;
  const { items, ...next } = now;
  return {
    ...changed(head, next),
    items: Object.entries(items)
      .map(([id, x]) => ({ id: Number(id), ...changed(old[Number(id)] ?? { notes: "", resolution: "" }, x) }))
      .filter((x) => Object.keys(x).length > 1),
  };
}
