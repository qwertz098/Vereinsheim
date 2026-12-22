// Answers of the Sports Badge commands (backend/app/badges/).
export const AREAS = ["endurance", "strength", "speed", "coordination"] as const;
export type Area = (typeof AREAS)[number];
export const LEVELS = ["bronze", "silver", "gold"] as const;
export type Level = (typeof LEVELS)[number];

export interface Result { id: number; day: string; discipline: string; result: string; points: number }
export interface Standing {
  member_id: number;
  name: string;
  year: number;
  age: number | null;
  possible: boolean;
  areas: { area: Area; points: number | null; results: Result[] }[];
  total: number;
  level: Level | null;
  next_level: Level | null;
  next_points: number;
  swim: "valid" | "first" | "expired" | "missing";
  swim_until: number | null;
  swims: { id: number; day: string; how: string; until: number }[];
  ready: boolean;
  award: Level | null;
  awards: { id: number; year: number; level: Level }[];
  years: number[];
}
export interface Suggestion { area: Area; names: string[] }
export interface ResultInput { id?: number; member_id: number; day: string; area: Area; discipline: string; result: string; points: number }
export interface SwimInput { member_id: number; day: string; how: string }

/** What entering needs, in the administration and through the coach's link; badges given only in the first. */
export interface BadgeApi {
  saveResult(input: ResultInput): Promise<Standing>;
  deleteResult(id: number): Promise<Standing>;
  saveSwim(input: SwimInput): Promise<Standing>;
  deleteSwim(id: number): Promise<Standing>;
  saveAward?(input: { member_id: number; year: number; level: Level }): Promise<Standing>;
  deleteAward?(id: number): Promise<Standing>;
}
