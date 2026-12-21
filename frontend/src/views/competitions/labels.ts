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
