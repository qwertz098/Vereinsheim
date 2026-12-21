// Kinds and levels: the shipped keys in the reader's language, the club's own names as they are.
import { KINDS, LEVELS } from "./types";

type T = (key: string) => string;

export function kindLabel(t: T, value: string): string {
  return KINDS.includes(value) ? t(`competitions.kinds.${value}`) : value;
}

export function levelLabel(t: T, value: string): string {
  return LEVELS.includes(value) ? t(`competitions.levels.${value}`) : value;
}

/** A season's name: "2026" or "2026/27". */
export function seasonName(year: number, startMonth: number): string {
  return startMonth === 1 ? String(year) : `${year}/${String((year + 1) % 100).padStart(2, "0")}`;
}

const two = (n: number) => String(n).padStart(2, "0");

/** A value in thousandths of the unit as the server writes it (backend rules.format_value): times as h:mm:ss.cc,
 * m:ss.cc or ss.cc, numbers with the discipline's decimals; German with a decimal comma. */
export function formatValue(value: number | null, measure: string, decimals: number, locale: string): string {
  if (value === null || measure === "place" || measure === "") return "";
  if (value < 0) return `-${formatValue(-value, measure, decimals, locale)}`;
  const mark = locale.startsWith("de") ? "," : ".";
  const whole = Math.floor(value / 1000);
  const fraction = decimals ? mark + String(value % 1000).padStart(3, "0").slice(0, decimals) : "";
  if (measure !== "time") return `${whole}${fraction}`;
  const hours = Math.floor(whole / 3600);
  const minutes = Math.floor((whole % 3600) / 60);
  const seconds = whole % 60;
  const head = hours ? `${hours}:${two(minutes)}:${two(seconds)}` : minutes ? `${minutes}:${two(seconds)}` : String(seconds);
  return head + fraction;
}
