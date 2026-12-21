// Answers of the coach payments' commands (backend/app/coachpay/).
export interface Line {
  session_id: number;
  day: string;
  group: string;
  start_time: string;
  end_time: string;
  role: "coach" | "helper";
  minutes: number;
  unit: "session" | "hour" | "";
  rate: number;
  amount: number;
  added_by_coach: boolean;
  late: boolean;
}

export interface Correction {
  id: number;
  amount: number;
  reason: string;
  created_at: string;
}

export interface Item {
  id: number;
  member_id: number | null;
  name: string;
  sessions: number;
  minutes: number;
  earned: number;
  corrections: number;
  amount: number;
  allowance: string;
  allowance_year: number | null;
  allowance_limit: number | null;
  allowance_before: number;
  allowance_after: number;
  account: string;
  warnings: string[];
  lines: Line[];
  correction_items: Correction[];
  sent: number;
}

export interface Run {
  id: number;
  period_start: string;
  period_end: string;
  period: string;
  status: "draft" | "final" | "cancelled";
  currency: string;
  total: number;
  people: number;
  computed_at: string | null;
  created_at: string;
  finalized_at: string | null;
  pay_on: string | null;
  has_file: boolean;
  downloaded_at: string | null;
  downloaded_by: string;
  cancelled_at: string | null;
  cancel_reason: string;
}

export interface RunDetail extends Run {
  items: Item[];
  notices: { waiting: number; rejected: number; deleted: number; outside: { name: string; day: string }[]; no_rate: number; late: number; stale: boolean; period_open: boolean };
  sepa: boolean;
  may_send: boolean;
  check: string;
  pay_on_default: string;
  allowance_years: number[];
  allowance_year: number;
}

export interface Runs {
  items: Run[];
  period: string;
  next_start: string;
  next_end: string;
}

export interface Rate {
  id: number;
  scope: "club" | "department" | "group" | "member";
  scope_id: number;
  scope_name: string;
  role: "coach" | "helper";
  unit: "session" | "hour";
  amount: number;
  valid_from: string;
  used: boolean;
  licences: string[]; // a person's rate: their valid coaching licences (module "qualifications")
}

export interface ConfirmRow {
  session_id: number;
  day: string;
  group: string;
  start_time: string;
  end_time: string;
  minutes: number;
  place: string;
  note: string;
  added_by: string;
  leaders: string[];
  state: "open" | "confirmed" | "rejected" | "changed";
  decision_note: string;
  paid: boolean;
}

export interface AllowanceRow {
  year: number;
  uel: number | null;
  ehrenamt: number | null;
  uel_default: boolean;
  ehrenamt_default: boolean;
}

export interface Person {
  member_id: number;
  name: string;
  allowance: "uel" | "ehrenamt" | "none";
  limit: number | null;
  paid: number;
  planned: number;
  remaining: number | null;
  percent: number;
  declaration: { id: number; declared_on: string; note: string; file_name: string } | null;
  account: boolean;
  archived: boolean;
  licences: string[]; // valid coaching licences (module "qualifications")
}

export interface CoachPaySettings {
  period: "month" | "quarter" | "half" | "year";
  payer_name: string;
  payer_iban: string;
  payer_bic: string;
  remittance: string;
  warn_percent: number;
  currency: string;
  sepa: boolean;
  payer_shown: string;
  payer_ready: boolean;
}

/** "1:30 h" from minutes. */
export function hours(minutes: number): string {
  return `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")} h`;
}
