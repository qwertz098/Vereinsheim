// Between the shapes the server sends and the forms of the halls. The server refuses fields it does not know, so what
// goes back is picked by name here, never the whole object that came in (an edited row carries names, counts, states).
import { toMinor } from "../../money";
import type { Booking, Facility, Hours, Item, Slot } from "./types";

function pick<T extends object, K extends keyof T>(from: T, keys: readonly K[]): Pick<T, K> {
  return Object.fromEntries(keys.map((k) => [k, from[k]])) as Pick<T, K>;
}

/** A new row has no id: the field is left out. */
const withId = <T extends { id: number | null }>(form: T) => ({ ...form, id: form.id ?? undefined });

/** An optional amount as typed: empty is none (null), text that is no amount is `wrong` and must not be sent. */
export function readAmount(text: string): { value: number | null; wrong: boolean } {
  const value = text.trim() ? toMinor(text) : null;
  return { value, wrong: value === null && !!text.trim() };
}

// --- bookings ---------------------------------------------------------------------------------------------------------

const BOOKING = [
  "id", "facility_id", "title", "kind", "group_id", "renter", "contact", "first_day", "last_day", "start_time", "end_time", "repeat", "skip_closed", "note",
] as const;

export type BookingForm = Omit<Pick<Booking, (typeof BOOKING)[number]>, "id" | "facility_id"> & { id: number | null; facility_id: number | null };

/** The form of a booking; a booking of one day shows no last day. */
export const bookingForm = (b: Booking): BookingForm => ({ ...pick(b, BOOKING), last_day: b.repeat === "none" && b.last_day === b.first_day ? "" : b.last_day });

export const bookingBody = (f: BookingForm) => ({ ...withId(pick(f, BOOKING)), last_day: f.last_day || null });

/** The day of a booking, its days, or its rhythm with first and last day. */
export function bookingDays(b: Pick<Booking, "repeat" | "first_day" | "last_day">, day: (iso: string) => string, t: (key: string, args: string[]) => string): string {
  if (b.repeat !== "none") return t(`facilities.repeat.${b.repeat}Until`, [day(b.first_day), day(b.last_day)]);
  return b.first_day === b.last_day ? day(b.first_day) : `${day(b.first_day)} – ${day(b.last_day)}`;
}

export interface RequestForm {
  title: string;
  kind: string;
  group_id: number;
  first_day: string;
  last_day: string;
  start_time: string;
  end_time: string;
  repeat: string;
  note: string;
}

/** A coach's request: only a repeated one has a last day, whatever was typed before "Once" was chosen again. */
export const requestBody = (f: RequestForm, facility_id: number | null) => ({ ...f, facility_id, last_day: f.repeat === "none" ? null : f.last_day || null });

// --- items ------------------------------------------------------------------------------------------------------------

const ITEM = [
  "id", "name", "category", "number", "facility_id", "location", "department_id", "purchase_date", "condition", "stock", "quantity", "note",
] as const;

export type ItemForm = Omit<Pick<Item, (typeof ITEM)[number]>, "id" | "purchase_date"> & { id: number | null; purchase_date: string; value: string };

export const itemForm = (i: Item, value: string): ItemForm => ({ ...pick(i, ITEM), purchase_date: i.purchase_date ?? "", value });

export const itemBody = (f: ItemForm, value: number | null) => ({ ...withId(pick(f, ITEM)), purchase_date: f.purchase_date || null, value });

// --- facilities -------------------------------------------------------------------------------------------------------

const FACILITY = [
  "id", "parent_id", "name", "kind", "owner", "capacity", "address", "covers", "holiday_closed", "public", "note", "sort", "active",
] as const;

/** Opening windows per weekday (0 Monday), none: closed that day; `always`: no hours at all. */
export type FacilityForm = Omit<Pick<Facility, (typeof FACILITY)[number]>, "id" | "capacity"> & {
  id: number | null;
  capacity: number | string | null; // a number field that was emptied holds ""
  always: boolean;
  open: { from: string; to: string }[][];
};

export const NEW_WINDOW = { from: "08:00", to: "22:00" };

/** The form of a facility; midnight as the end is 24:00 for the server and 00:00 in a time field. */
export function facilityForm(f: Facility): FacilityForm {
  return {
    ...pick(f, FACILITY),
    covers: [...f.covers],
    always: !Object.keys(f.hours).length,
    open: Array.from({ length: 7 }, (_, d) =>
      Object.keys(f.hours).length ? (f.hours[String(d)] ?? []).map(([from, to]) => ({ from, to: to === "24:00" ? "00:00" : to })) : [{ ...NEW_WINDOW }],
    ),
  };
}

export function facilityBody(f: FacilityForm) {
  const hours: Hours = f.always
    ? {}
    : Object.fromEntries(f.open.map((day, d) => [String(d), day.map((w): [string, string] => [w.from, w.to === "00:00" ? "24:00" : w.to])]));
  return { ...withId(pick(f, FACILITY)), capacity: f.capacity === "" ? null : f.capacity, hours };
}

// --- occupancy --------------------------------------------------------------------------------------------------------

/** How many conflicts the slots have: two that meet are one, a slot on a closed day or outside the hours is one. */
export function conflictCount(slots: Slot[]): number {
  const found = new Set<string>();
  for (const s of slots) {
    if (s.occupies) for (const other of s.conflict_with ?? []) found.add([s.key, other].toSorted().join(" "));
  }
  return found.size;
}
