// Answers of the guided procedures (backend/app/guides/).
export type Kind = "setup" | "coach_new" | "coach_change" | "board_change";
export interface Person {
  member_id: number;
  name: string;
}
export interface GuideStep {
  key: string;
  state: "open" | "waiting" | "done" | "skipped";
  auto: boolean;
  detail: string;
  by: string;
  on: string | null;
  may: boolean;
  right: string;
}
export interface GuideRow {
  id: number;
  kind: Kind;
  leaving: Person[];
  joining: Person[];
  done: number;
  steps_total: number;
  created_by: string;
  created_on: string;
  finished_on: string | null;
}
export interface Guide extends GuideRow {
  steps: GuideStep[];
  leads: { group_id: number; name: string; role: "coach" | "helper"; since: string; until: string | null }[];
}

const names = (people: Person[]) => people.map((p) => p.name).join(", ");
/** Who it is about, in one line: "Olga Alt → Nils Neu". */
export function peopleText(g: GuideRow): string {
  return [names(g.leaving), names(g.joining)].filter(Boolean).join(" → ");
}
