// Answers of the competitions commands (backend/app/competitions/).
export type Measure = "time" | "distance" | "points" | "number" | "place";
export type EntryState = "planned" | "registered" | "started" | "dns" | "dsq";
export const STATES: EntryState[] = ["planned", "registered", "started", "dns", "dsq"];
export const MEASURES: Measure[] = ["time", "distance", "points", "number", "place"];
export const KINDS = ["league", "tournament", "championship", "race", "friendly"];
export const LEVELS = ["club", "district", "state", "national", "international"];

export interface Discipline {
  id: number;
  name: string;
  measure: Measure;
  unit: string;
  decimals: number;
  better: "lower" | "higher";
  allow_negative: boolean;
  team: boolean;
  department_id: number | null;
  active: boolean;
  sort: number;
  used: number;
}

export interface PersonRef {
  member_id: number;
  name: string;
}

export interface Team {
  id: number;
  name: string;
  group_id: number | null;
  members: PersonRef[];
}

export interface Entry {
  id: number;
  event_id: number;
  member_id: number | null;
  team_id: number | null;
  name: string;
  forgotten: boolean;
  archived: boolean;
  discipline_id: number | null;
  discipline_name: string;
  measure: string;
  unit: string;
  better: string;
  category: string;
  age_class: string;
  age_class_by_hand: boolean;
  state: EntryState;
  place: number | null;
  value: number | null;
  result: string;
  fee?: number | null; // the board's only
  note?: string;
  medal: number;
  pb: boolean;
  updated_at: string;
}

export interface CompetitionEvent {
  id: number;
  name: string;
  start_date: string;
  end_date: string | null;
  place: string;
  kind: string;
  level: string;
  department_id: number | null;
  department_name: string;
  group_id: number | null;
  group_name: string;
  hp_event_id: number | null;
  results_public: boolean;
  note?: string; // the board's only
  entries: number;
  medals: number[];
  fees?: number;
  updated_at: string;
}

export interface EventDetail extends CompetitionEvent {
  items: Entry[];
  teams: Team[];
  roster: PersonRef[];
  categories: string[]; // used so far, for suggestions
  age_classes: string[]; // of the settings
}

export interface AdminEvent extends EventDetail {
  calendar: { id: number; title: string; start_date: string; status: string; path: string | null } | null;
}

export interface CoachEventDetail extends EventDetail {
  editable: boolean;
  disciplines: Discipline[];
}

export interface Ranked {
  member_id: number | null;
  name: string;
  starts: number;
  medals: number[];
  pbs: number;
}

export interface Settings {
  kinds: string[];
  levels: string[];
  age_basis: "year" | "day";
  age_classes: { name: string; min_age: number | null; max_age: number | null }[];
  season_start: number;
  coach_entries: boolean;
  coach_events: boolean;
  coach_days: number;
  results_topic: string | null;
  results_ok: boolean;
  choices: { topic: string; title: string }[];
}

/** What the entry editor sends (the server parses the result as typed). */
export interface EntryInput {
  id?: number;
  member_id?: number | null;
  team_id?: number | null;
  discipline_id: number | null;
  category: string;
  age_class: string | null;
  state: EntryState;
  place: number | null;
  result: string;
  fee?: number | null;
  note?: string;
}

export interface TeamInput {
  id?: number;
  name: string;
  member_ids: number[];
  from_group: boolean;
}
