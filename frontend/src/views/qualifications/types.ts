// Answers of the qualifications commands (backend/app/qualifications/).
export type Kind = "licence" | "youth_leader" | "first_aid" | "lifeguard" | "referee" | "other";
export const KINDS: Kind[] = ["licence", "youth_leader", "first_aid", "lifeguard", "referee", "other"];
export type Level = "none" | "declaration" | "certificate";
export const LEVELS: Level[] = ["none", "declaration", "certificate"];

export interface QualType {
  id: number;
  name: string;
  kind: Kind;
  validity_years: number | null;
  renewal_hours: number | null;
  coaching: boolean;
  active: boolean;
  sort: number;
  used: number;
}

export interface QualRecord {
  id: number;
  member_id: number;
  type_id: number;
  type_name: string;
  kind: Kind;
  coaching: boolean;
  obtained_on: string;
  valid_until: string | null;
  number: string;
  issuer: string;
  hours: number | null;
  renewal_hours: number | null;
  note: string;
  scan: { name: string; media_type: string; size: number } | null;
  renews_id: number | null;
  current: boolean;
  state: "valid" | "due" | "expired" | "renewed";
}

export interface Lead {
  group_id: number;
  name: string;
  role: "coach" | "helper";
  minors: boolean;
}

export interface Proof {
  needed: Level;
  state: "valid" | "due" | "expired" | "missing" | "entries" | "not_required";
  until: string | null;
  kind: "certificate" | "declaration" | "";
  requirement: "auto" | Level;
  invited_on: string | null;
}

export interface PersonRow {
  member_id: number;
  name: string;
  leads: Lead[];
  records: QualRecord[];
  state: "valid" | "due" | "expired" | "none";
  proof: Proof | null;
}

export interface Overview {
  today: string;
  days_ahead: number;
  certificates: boolean;
  counts: Record<string, number>;
  people: PersonRow[];
  lead_check: string;
}

export interface Certificate {
  id: number;
  kind: "certificate" | "declaration";
  issued_on: string | null;
  seen_on: string;
  seen_by: string;
  clear: boolean;
}

export interface PersonDetail {
  member_id: number;
  name: string;
  archived: boolean;
  leads: Lead[];
  records: QualRecord[];
  proof: Proof | null;
  certificates: Certificate[] | null;
  max_age_months: number;
}

export interface QualSettings {
  days_ahead: number;
  recheck_years: number;
  max_age_months: number;
  retention_months: number;
  coach_needs: Level;
  helper_needs: Level;
  lead_check: "off" | "warn" | "block";
  remind_people: boolean;
  remind_board: boolean;
  language: string;
  mail_ready: boolean;
}

/** The traffic light of a state: green, amber, red or grey. */
export function light(state: string): "green" | "amber" | "red" | "grey" {
  if (state === "valid") return "green";
  if (state === "due") return "amber";
  if (state === "expired" || state === "missing" || state === "entries" || state === "talk") return "red";
  return "grey";
}

/** The person of the address (?person=<id>); anything but a number is nobody. */
export function personId(value: unknown): number | null {
  return typeof value === "string" && /^[1-9]\d{0,14}$/.test(value) ? Number(value) : null;
}

/** The text key naming a proof: the one that is held, or else the one that is needed. */
export function proofName(proof: { kind: string; needed: string }): "declaration" | "certificate" {
  return (proof.kind || proof.needed) === "declaration" ? "declaration" : "certificate";
}

/** The text key that tells whether a kind counts as a coaching licence, where its group does not say so already. */
export function coachingMark(type: Pick<QualType, "kind" | "coaching">): "coachingShort" | "notCoaching" | null {
  if (type.coaching === (type.kind === "licence")) return null;
  return type.coaching ? "coachingShort" : "notCoaching";
}

/** Read a chosen file as a data URL (scans go to the server that way). */
export function readFile(file: File): Promise<string> {
  return new Promise((done, fail) => {
    const reader = new FileReader();
    reader.addEventListener("load", () => done(String(reader.result)), { once: true });
    reader.addEventListener("error", () => fail(reader.error), { once: true });
    reader.readAsDataURL(file);
  });
}
