// Shapes of the assembly commands' answers (backend app/assembly/*.py).
import { api } from "../../api";
import type { MemberHit } from "../../types";

export type Form = "email" | "post" | "website";
export const FORMS: Form[] = ["email", "post", "website"];
export const BODY_KINDS = ["general", "board", "department", "youth", "committee", "other"] as const;
export const OFFICE_KINDS = ["chair", "deputy", "treasurer", "secretary", "youth_warden", "member", "auditor", "other"] as const;
export const ITEM_KINDS = ["info", "resolution", "statute", "election"] as const;
export const MAJORITIES = ["simple", "absolute", "two_thirds", "three_quarters"] as const;

export interface Term {
  id: number;
  office_id: number;
  member_id: number | null;
  name: string;
  start_on: string;
  end_on: string | null;
  ended_on: string | null;
  end_reason: string;
  meeting_id: number | null;
  meeting_title: string;
  note: string;
  state: "current" | "overdue" | "ending" | "ended" | "future";
}

export interface Office {
  id: number;
  body_id: number;
  name: string;
  kind: string;
  seats: number;
  term_years: number;
  until_successor: boolean;
  active: boolean;
  sort: number;
  holders: Term[];
  vacant: number;
}

export interface Body {
  id: number;
  name: string;
  kind: string;
  department_id: number | null;
  department_name: string;
  invite_days: number;
  invite_forms: Form[];
  motion_days: number;
  voters: "members" | "department" | "offices";
  min_age: number | null;
  max_age: number | null;
  min_months: number;
  active_only: boolean;
  paused_vote: boolean;
  minors: "none" | "guardians_invited" | "guardians_vote";
  proxies: boolean;
  proxy_limit: number;
  quorum_kind: "none" | "count" | "percent";
  quorum_value: number;
  abstentions_count: boolean;
  calendar: boolean;
  active: boolean;
  sort: number;
  offices: Office[];
  meetings: number;
}

export interface Attachment {
  id: number;
  item_id: number | null;
  name: string;
  media_type: string;
  size: number;
}

export interface Candidate {
  id: number;
  member_id: number | null;
  name: string;
  votes: number | null;
  elected: boolean;
  accepted: boolean;
  elected_in: number | null; // elected in this earlier ballot: does not stand in the further one
}

export interface Item {
  id: number;
  pos: number;
  number: number;
  title: string;
  description: string; // Markdown, like the other longer texts; *_html is what it looks like
  description_html: string;
  kind: (typeof ITEM_KINDS)[number];
  majority: (typeof MAJORITIES)[number];
  abstentions_count: boolean | null;
  counts_abstentions: boolean;
  secret: boolean;
  office_id: number | null;
  office_name: string;
  seats: number;
  motion_id: number | null;
  yes: number | null;
  no: number | null;
  abstain: number | null;
  invalid: number | null;
  ballots: number | null;
  present_votes: number | null;
  quorum_met: boolean | null; // of the votes present at the vote; null: not voted, or no quorum asked
  outcome: string;
  resolution: string;
  resolution_html: string;
  notes: string;
  notes_html: string;
  rounds: { candidates: { name: string; votes: number }[]; outcome: string; present_votes?: number | null }[];
  voted_at: string | null;
  applied_at: string | null;
  candidates: Candidate[];
  attachments: Attachment[];
}

export interface Motion {
  id: number;
  member_id: number | null;
  name: string;
  title: string;
  text: string;
  text_html: string;
  received_on: string;
  late: boolean;
  status: string;
  item_id: number | null;
}

export interface MeetingRow {
  id: number;
  body_id: number;
  body_name: string;
  title: string;
  kind: "ordinary" | "extraordinary";
  day: string;
  start_time: string | null;
  place: string;
  online_url: string;
  status: "planned" | "invited" | "open" | "closed" | "cancelled";
  invited_on: string | null;
  latest_invite_day: string | null;
  late: boolean;
  locked: boolean;
}

export interface Signed {
  by: string;
  at: string | null;
  typed: boolean;
}

export interface Meeting extends MeetingRow {
  end_time: string | null;
  invite_forms: Form[];
  invite_note: string;
  invite_note_html: string;
  motion_deadline: string | null;
  body_forms: Form[];
  proxies: boolean;
  proxy_limit: number;
  items: Item[];
  motions: Motion[];
  attachments: Attachment[];
  invitations: { email: number; post: number; guardian: number; printed: number };
  to_tell: { email: number; post: number }; // cancelled: who holds an invitation
  told_at: string | null;
  calendar_id: number | null;
  calendar_status: string;
  post_id: number | null;
  entitled_count: number;
  present_votes: number;
  quorum_needed: number;
  quorum_met: boolean;
  chair_name: string;
  taker_name: string;
  minutes_intro: string;
  minutes_intro_html: string;
  minutes_end: string;
  minutes_end_html: string;
  chair_signed: Signed | null;
  taker_signed: Signed | null;
  opened_at: string | null;
  recorded: boolean;
  closed_at: string | null;
  locked_at: string | null;
  minutes_sent_at: string | null;
  cancel_reason: string;
  created_by: string;
}

export interface InvitePreview {
  forms: Form[];
  deadlines: Record<string, string>;
  latest: string | null;
  today: string;
  late: boolean;
  voters: number;
  through_guardian: number;
  copies: number;
  resting: number;
  emails: number;
  letters: number;
  letters_without_address: number;
  without: number;
  no_birth_date: number;
  excluded: Record<string, number>;
  invited: number;
  email_ready: boolean;
  website_ready: boolean;
  may_send: boolean;
}

export interface Invitation {
  id: number;
  member_id: number | null;
  name: string;
  channel: "email" | "post";
  guardian: boolean;
  made_on: string;
  printed_at: string | null;
  replaced_day: string | null; // an earlier invitation, to this day: the meeting moved since
  status: string;
}

export interface CheckinRow {
  member_id: number;
  name: string;
  right: "vote" | "guardian";
  guardians: string[];
  state: "absent" | "present" | "left" | "proxy" | "guardian";
  attendee_id: number | null;
  holder_name: string;
  carries: number;
}

export interface Checkin {
  meeting_id: number;
  status: string;
  locked: boolean;
  entitled: number;
  present_votes: number;
  quorum_needed: number;
  quorum_met: boolean;
  proxies: boolean;
  proxy_limit: number;
  people: CheckinRow[];
  guests: { attendee_id: number; name: string; left: boolean }[];
  others: { attendee_id: number; name: string; left: boolean; member_id: number | null; role: "member" | "guardian" | "proxy" }[];
}

/** Germany's states; their names are proper names, the same in every language here. */
export const STATES: Record<string, string> = {
  BW: "Baden-Württemberg", BY: "Bayern", BE: "Berlin", BB: "Brandenburg", HB: "Bremen", HH: "Hamburg", HE: "Hessen", MV: "Mecklenburg-Vorpommern",
  NI: "Niedersachsen", NW: "Nordrhein-Westfalen", RP: "Rheinland-Pfalz", SL: "Saarland", SN: "Sachsen", ST: "Sachsen-Anhalt", SH: "Schleswig-Holstein",
  TH: "Thüringen",
};

export interface Settings {
  national_holidays: boolean;
  state: string;
  extra_holidays: string[];
  workday: boolean;
  post_days: number;
  remind_days: number;
}

interface Person {
  member_id: number;
  name: string;
  first_name: string;
  last_name: string;
  member_no: string | null;
}

/** The member search of the module (today's members, names only), shaped for MemberPicker. */
export async function searchPeople(q: string): Promise<{ items: MemberHit[] }> {
  const found = await api.get<{ items: Person[] }>("/assembly/people", { q });
  return {
    items: found.items.map((p) => ({
      id: p.member_id, member_no: p.member_no, first_name: p.first_name, last_name: p.last_name, city: "", status: "active", family: null,
    })),
  };
}

/** All attachments of a meeting: its own and those of its agenda. */
export const attachmentsOf = (m: Meeting): Attachment[] => [...m.attachments, ...m.items.flatMap((i) => i.attachments)];
export const attachmentUrl = (id: number): string => `/api/v1/assembly/attachments/${id}/file`;

/** A chosen file as the data URL the server takes. */
export function readFile(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener("load", () => resolve(String(reader.result)), { once: true });
    reader.addEventListener("error", () => reject(reader.error), { once: true });
    reader.readAsDataURL(file);
  });
}
