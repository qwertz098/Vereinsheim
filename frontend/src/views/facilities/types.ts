// Shapes of the halls' commands (backend app/facilities). Days as yyyy-mm-dd, times "HH:MM" (the club's clock),
// amounts in minor units of the club's currency.
export type Hours = Record<string, [string, string][]>;

export interface Facility {
  id: number;
  parent_id: number | null;
  name: string;
  full_name: string;
  kind: string;
  owner: string;
  capacity: number | null;
  address: string;
  covers: number[];
  hours: Hours;
  holiday_closed: boolean;
  public: boolean;
  note: string;
  sort: number;
  active: boolean;
  feed: boolean;
}

export interface Slot {
  key: string;
  kind: "training" | "booking" | "closure";
  facility_id: number;
  day: string;
  end_day: string;
  start_time: string;
  end_time: string;
  title: string;
  booking_id?: number | null;
  booking_kind?: string;
  status: string;
  group_id?: number | null;
  repeat?: string;
  occupies: boolean;
  conflict: boolean;
  conflict_with?: string[];
  mine?: boolean;
}

export interface Booking {
  id: number;
  facility_id: number;
  facility_name: string;
  title: string;
  kind: string;
  group_id: number | null;
  group_name: string;
  renter: string;
  contact: string;
  first_day: string;
  last_day: string;
  start_time: string;
  end_time: string;
  repeat: string;
  skip_closed: boolean;
  status: string;
  requested_by: string;
  decided_at: string | null;
  reason: string;
  note: string;
  skipped: string[];
}

export interface Conflict {
  day: string;
  reason: "closed" | "hours" | "booking" | "training";
  title: string;
  facility_id: number | null;
  start_time: string;
  end_time: string;
}

export interface Check {
  days: number;
  first: string | null;
  last: string | null;
  conflicts: Conflict[];
}

export interface Option {
  id: number;
  name: string;
}

export interface Item {
  id: number;
  name: string;
  category: string;
  number: string;
  facility_id: number | null;
  facility_name: string;
  location: string;
  department_id: number | null;
  department_name: string;
  value: number | null;
  purchase_date: string | null;
  condition: string;
  stock: boolean;
  quantity: number;
  lent: number;
  available: number;
  overdue: number;
  note: string;
}

export interface Lending {
  id: number;
  item_id: number;
  item_name: string;
  item_number: string;
  quantity: number;
  member_id: number | null;
  group_id: number | null;
  borrower: string;
  lent_on: string;
  due_on: string | null;
  returned_on: string | null;
  missing: number;
  overdue: boolean;
  reminders: number;
  reminded_on: string | null;
  note: string;
}

export interface ItemNote {
  id: number;
  kind: string;
  quantity: number;
  day: string;
  text: string;
  lending_id: number | null;
}

export interface Key {
  id: number;
  number: string;
  doors: string;
  facility_id: number | null;
  facility_name: string;
  deposit: number | null;
  state: string;
  note: string;
  issue_id: number | null;
  member_id: number | null;
  holder: string;
  issued_on: string;
  issue_deposit: number | null;
  deposit_paid: boolean;
  leaving: string | null;
}

export interface KeyIssue {
  id: number;
  key_id: number;
  member_id: number | null;
  holder: string;
  issued_on: string;
  deposit: number | null;
  deposit_paid: boolean;
  returned_on: string | null;
  deposit_back: boolean;
  lost_on: string | null;
  signed_issue: boolean;
  signed_return: boolean;
  note: string;
}

export interface DueKey {
  issue_id: number;
  key_id: number;
  number: string;
  doors: string;
  member_id: number | null;
  holder: string;
  leaving: string | null;
  reminded_on: string | null;
}

export interface Notices {
  requests: number;
  overdue: number;
  keys_to_collect: number;
}

/** yyyy-mm-dd plus `n` days (calendar days, no time zone involved). */
export function addDays(iso: string, n: number): string {
  const [y, m, d] = iso.split("-").map(Number) as [number, number, number];
  return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10);
}

/** Monday of the week of `iso`. */
export function mondayOf(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number) as [number, number, number];
  const wd = (new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7;
  return addDays(iso, -wd);
}

/** The days from `first` to `last`, both included. */
export function daysBetween(first: string, last: string): string[] {
  const out: string[] = [];
  for (let d = first; d <= last && out.length < 62; d = addDays(d, 1)) out.push(d);
  return out;
}

/** Does a slot fall on `day` (a closure spans its days)? */
export const onDay = (s: Slot, day: string): boolean => s.day <= day && day <= s.end_day;
