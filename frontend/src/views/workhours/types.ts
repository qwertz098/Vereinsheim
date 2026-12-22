// Answers of the work hours' commands (backend/app/workhours/).
export interface Signup {
  id: number;
  member_id: number;
  name: string;
  state: "signed" | "waiting";
  outcome: "" | "done" | "absent";
  via: "board" | "link";
  created_at: string;
}

export interface Slot {
  id: number;
  task_id: number;
  label: string;
  day: string;
  start_time: string;
  end_time: string;
  needed: number;
  minutes: number;
  lead_member_id: number | null;
  lead_name: string;
  signed: number;
  waiting: number;
  begun: boolean;
  signups: Signup[];
}

export interface Task {
  id: number;
  name: string;
  day: string;
  end_day: string | null;
  place: string;
  note: string;
  lead_member_id: number | null;
  lead_name: string;
  open: boolean;
  needed: number;
  signed: number;
  waiting: number;
  slots: Slot[];
}

export interface Booking {
  id: number;
  member_id: number;
  name: string;
  day: string;
  year: number;
  minutes: number;
  task_id: number | null;
  task_name: string;
  from_shift: boolean;
  note: string;
  state: "booked" | "proposed";
  created_by: string;
  confirmed_by: string;
  created_at: string;
}

export interface PersonLine {
  member_id: number | null;
  name: string;
  owed: number;
  why: string;
  months: number;
  done: number;
  no_birth_date: boolean;
}

export interface Account {
  key: string;
  family_id: number | null;
  name: string;
  payer_id: number | null;
  payer_name: string;
  owed: number;
  done: number;
  missing: number;
  amount: number;
  capped: boolean;
  people: PersonLine[];
  charged: boolean;
  claim_run_id: number | null;
}

export interface Balances {
  year: number;
  rate: number;
  currency: string;
  minor_units: number;
  closed: boolean;
  closed_on: string | null;
  closed_by: string;
  owed: number;
  done: number;
  missing: number;
  total: number;
  proposed: number;
  check: string;
  accounts: Account[];
}

export interface Exemption {
  member_id: number;
  name: string;
  year: number;
  minutes: number;
  reason: string;
}

export interface WorkSettings {
  minutes: number;
  age_from: number | null;
  age_to: number | null;
  category_minutes: Record<string, number>;
  fee_exempt_free: boolean;
  paused_free: boolean;
  family: boolean;
  family_cap: number | null;
  prorate: boolean;
  rate: number;
  cancel_hours: number;
  report_hours: boolean;
  link_days: number;
  currency: string;
  categories: { id: number; name: string }[];
  fees: boolean;
}

export interface LinkRow {
  id: number;
  member_id: number;
  name: string;
  state: "active" | "blocked" | "expired" | "former";
  created_at: string;
  expires_at: string | null;
}

export interface ShiftToConfirm {
  slot: Slot;
  task_name: string;
}
