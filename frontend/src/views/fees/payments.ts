// Shapes of the payment status's answers (backend app/payments) shared by the open items, the bank import and the
// member's account.

export type PayState = "expected" | "open" | "part" | "paid" | "credit" | "returned" | "written_off" | "carried";

export interface Claim {
  item_id: number;
  run_id: number;
  run_kind: "main" | "supplement" | "extra";
  period_start: string;
  period_end: string;
  payer_member_id: number | null;
  family_id: number | null;
  payer_name: string;
  names: string;
  amount_cents: number;
  paid_cents: number;
  open_cents: number;
  state: PayState;
  overdue: boolean;
  due_on: string | null;
  method: "sepa" | "transfer" | "cash";
  return_reason: string;
  reminder_level: number;
  reminded_on: string | null;
  reminder_due: boolean;
  currency: string;
  reference: string;
}

export interface Entry {
  id: number;
  booked_on: string;
  amount_cents: number;
  way: string;
  reason: string;
  note: string;
  counterparty: string;
  actor: string;
  receipt_no: number | null;
  receipt_label: string; // the number as the club shows it (Settings › Letterhead)
  carried_to_run: number | null;
  imported: boolean;
  assumed: boolean;
  reverses_id: number | null;
  reversed: boolean;
  reversible: boolean;
}

export interface ClaimDetail extends Claim {
  lines: { kind: string; name: string; department: string; amount_cents: number; note?: string }[];
  entries: Entry[];
  reminders: { level: number; due_on: string; open_cents: number; way: string; created_at: string }[];
  payer_stopped: boolean;
  fee_suggestion_cents: number;
  fee_clause: boolean;
}

// SEPA reason codes of returned debits offered when recording a return (the server knows them all)
export const RETURN_REASONS = ["AM04", "MD06", "AC04", "AC01", "MS02", "MS03", "MD01", "MD07", "AC06", "AG01", "SL01"];

/** "1 Jan 2026 – 30 Jun 2026", or one day for claims asked for on their own (extra runs). */
export function periodLabel(c: Pick<Claim, "run_kind" | "period_start" | "period_end">, day: (iso: string) => string): string {
  return c.run_kind === "extra" ? day(c.period_start) : `${day(c.period_start)} – ${day(c.period_end)}`;
}
