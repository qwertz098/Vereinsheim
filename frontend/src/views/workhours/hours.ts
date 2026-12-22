// Hours as the work hours keep them: whole minutes, shown as h:mm, typed as "2", "1,5", "1.5" or "1:30".

/** Minutes as "h:mm" (2:05). */
export function hm(minutes: number): string {
  const sign = minutes < 0 ? "-" : "";
  const m = Math.abs(minutes);
  return `${sign}${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`;
}

/** Typed hours as minutes, or null when they cannot be read. */
export function parseHours(text: string): number | null {
  const value = text.trim();
  const clock = /^(\d{1,3}):([0-5]\d)$/.exec(value);
  if (clock) return Number(clock[1]) * 60 + Number(clock[2]);
  const decimal = /^(\d{1,3})(?:[.,](\d{1,2}))?$/.exec(value);
  if (!decimal) return null;
  return Math.round(Number(`${decimal[1]}.${decimal[2] ?? "0"}`) * 60);
}

/** "12:30" as minutes of the day. */
const ofDay = (time: string) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3, 5));

/** The length of a shift in minutes; one that ends at or before its start runs past midnight. */
export function shiftMinutes(start: string, end: string): number {
  const length = ofDay(end) - ofDay(start);
  return length > 0 ? length : length + 24 * 60;
}
