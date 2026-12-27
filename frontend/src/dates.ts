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

const DAY = 86_400_000;
const at = (iso: string) => new Date(`${iso}T12:00:00Z`);
const isoOf = (d: Date) => d.toISOString().slice(0, 10);

/** Easter Sunday (Gregorian calendar, Meeus/Jones/Butcher). */
function easter(year: number): Date {
  const a = year % 19;
  const b = Math.floor(year / 100);
  const c = year % 100;
  const h = (19 * a + b - Math.floor(b / 4) - Math.floor((b - Math.floor((b + 8) / 25) + 1) / 3) + 15) % 30;
  const l = (32 + 2 * (b % 4) + 2 * Math.floor(c / 4) - h - (c % 4)) % 7;
  const m = Math.floor((a + 11 * h + 22 * l) / 451);
  const n = h + l - 7 * m + 114;
  return new Date(Date.UTC(year, Math.floor(n / 31) - 1, (n % 31) + 1, 12));
}

/** Whether banks collect on this day (TARGET, as in the server's sepa.target_day): no weekend, 1 January, Good Friday,
 * Easter Monday, 1 May, 25 or 26 December. */
export function isBankDay(iso: string): boolean {
  const d = at(iso);
  if ([0, 6].includes(d.getUTCDay()) || ["01-01", "05-01", "12-25", "12-26"].includes(iso.slice(5))) return false;
  const fromEaster = Math.round((d.getTime() - easter(d.getUTCFullYear()).getTime()) / DAY);
  return fromEaster !== -2 && fromEaster !== 1;
}

/** The collection day to propose for a file made on `iso`: five days on, moved to a bank day, and at least two bank
 * days ahead (the server refuses less). */
export function proposedCollection(iso: string): string {
  const d = at(iso);
  let ahead = 0;
  for (let days = 1; ; days++) {
    d.setTime(d.getTime() + DAY);
    if (!isBankDay(isoOf(d))) continue;
    ahead += 1;
    if (days >= 5 && ahead >= 2) return isoOf(d);
  }
}
