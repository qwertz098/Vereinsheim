// Answers of the honours' commands (backend/app/honours/admin.py).
export interface HonourType {
  id: number;
  name: string;
  kind: "pin" | "honorary" | "other";
  years: number | null;
  fee_exempt: boolean;
  active: boolean;
  sort: number;
  used: number;
}

export interface Due {
  member_id: number;
  name: string;
  years: number;
  day: string;
  joined_on: string;
  honour_id: number | null;
  honour_name: string;
  suggested_type_id: number | null;
  may_publish: boolean;
}

export interface Birthday {
  member_id: number;
  name: string;
  age: number;
  day: string;
  honour_id: number | null;
  honour_name: string;
  may_publish: boolean;
}

export interface Honour {
  id: number;
  member_id: number;
  name: string;
  type_id: number;
  type_name: string;
  kind: string;
  occasion: "anniversary" | "birthday" | "other";
  years: number | null;
  honoured_on: string;
  reason: string;
  created_by: string;
}

export interface HonourSettings {
  milestones: number[];
  birthdays: number[];
  yearly_from: number | null;
  count_paused: boolean;
  topic: string | null;
  topic_ok: boolean;
  choices: { topic: string; title: string }[];
  certificate_title: string;
  certificate_text: string;
  certificate_text_birthday: string;
  certificate_text_other: string;
  default_title: string;
  default_text: string;
  default_text_birthday: string;
  default_text_other: string;
  signers: string[];
  place: string;
  placeholders: string[];
}

/** "10, 25, 40" as numbers (anything else is dropped). */
export function numbers(text: string): number[] {
  return [...new Set(text.split(/[\s,;]+/).map((x) => Number(x)).filter((x) => Number.isInteger(x) && x > 0))].toSorted((a, b) => a - b);
}

export interface Prefill {
  member_id: number;
  name: string;
  occasion: "anniversary" | "birthday" | "other";
  years: number | null;
  type_id: number | null;
}
