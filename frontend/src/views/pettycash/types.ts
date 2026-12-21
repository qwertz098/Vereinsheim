// Shapes of the petty cash commands (backend app/pettycash). Amounts in minor units of the club's currency.
export interface Keeper {
  admin_user_id: number | null;
  member_id: number | null;
  name: string;
}
export interface Count {
  id: number;
  day: string;
  counted: number;
  book: number;
  difference: number;
  counted_by: string;
  note: string;
  created_by: string;
  created_at: string;
}
export interface Box {
  id: number;
  name: string;
  department_id: number | null;
  department: string;
  opening_balance: number;
  opening_on: string;
  allow_negative: boolean;
  closed_on: string | null;
  note: string;
  balance: number;
  entries: number;
  keepers: Keeper[];
  mine: boolean;
  last_count: Count | null;
  currency: string;
}
export interface BoxList {
  items: Box[];
  currency: string;
  all: boolean;
}
export type Direction = "in" | "out";
export type Kind = "booking" | "bank" | "transfer" | "difference" | "reversal";
export interface Entry {
  id: number;
  box_id: number;
  number: number;
  /** the number as the club shows it, the same as on the voucher */
  label: string;
  day: string;
  direction: Direction;
  amount: number;
  kind: Kind;
  text: string;
  category_id: number | null;
  category: string;
  receipt: { name: string; media_type: string; size: number } | null;
  reverses_number: number | null;
  reversed_by_number: number | null;
  reverses_label: string;
  reversed_by_label: string;
  peer_box: string;
  created_by: string;
  created_at: string;
  fixed: "" | "closed" | "counted" | "reversed" | "locked";
  editable_until: string;
  receipt_replaceable: boolean;
  can_reverse: boolean;
  changes: number;
  balance: number;
}
export interface EntryList {
  box: Box;
  year: number | null;
  month: number | null;
  opening: number;
  income: number;
  expense: number;
  closing: number;
  items: Entry[];
  counts: Count[];
}
export interface Category {
  id: number;
  name: string;
  kind: "income" | "expense" | "both";
  active: boolean;
  sort: number;
  used: number;
}
export interface PettyCashSettings {
  lock_days: number;
  currency: string;
  max_receipt_mb: number;
}
