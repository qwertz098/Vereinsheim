// Dates in the app: days are ISO strings ("2026-12-20") as the server sends them, shown in the reader's language.
// "Today" is the club's day (its time zone from club_look), not the browser's UTC date.
import { look } from "./theme";

/** Today in the club's time zone, as yyyy-mm-dd. */
export function todayIso(): string {
  const tz = look.timezone || undefined;
  try {
    return new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  } catch {
    return new Intl.DateTimeFormat("en-CA").format(new Date());
  }
}

/** A day (yyyy-mm-dd) in the reader's language, e.g. 20.12.2026; the day stays the same in every time zone. */
export function formatDay(iso: string | null | undefined, locale: string): string {
  if (!iso) return "";
  const [y, m, d] = iso.split("-").map(Number) as [number, number, number];
  return new Intl.DateTimeFormat(locale, { year: "numeric", month: "2-digit", day: "2-digit", timeZone: "UTC" }).format(
    new Date(Date.UTC(y, m - 1, d)),
  );
}

/** The day itself, or the Monday after when it is a Saturday or Sunday (banks do not collect then). */
export function nextWeekday(iso: string): string {
  const d = new Date(`${iso}T12:00:00Z`);
  while ([0, 6].includes(d.getUTCDay())) d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}
