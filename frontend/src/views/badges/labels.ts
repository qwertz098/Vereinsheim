// The sentences about a person's Sports Badge: what is missing for the next one, how long the swimming counts.
import type { Standing } from "./types";

type T = (key: string, values?: unknown[] | number, n?: number) => string;

export function nextText(t: T, s: Standing): string {
  if (!s.possible) return t("badges.tooYoung");
  if (s.level === null) return t("badges.areasMissing", [s.next_points], s.next_points);
  const reached = t("badges.enoughFor", [t(`badges.levels.${s.level}`), s.total]);
  const more = s.next_level ? ` ${t("badges.moreFor", [s.next_points, t(`badges.levels.${s.next_level}`)], s.next_points)}` : "";
  return `${reached}${s.swim === "valid" ? "" : ` ${t("badges.swimLeft")}`}${more}`;
}

export function swimText(t: T, s: Standing): string {
  if (s.swim === "missing") return t("badges.swimMissing");
  if (s.swim === "first") return t("badges.swimFirst", [s.year]);
  return t(s.swim === "expired" ? "badges.swimUntilPast" : "badges.swimUntil", [s.swim_until]);
}
