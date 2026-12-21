// Answers of the donations' commands (backend/app/donations/).
export type Kind = "money" | "in_kind" | "expense";

export interface Donation {
  id: number;
  donor_id: number;
  donor_name: string;
  member_id: number | null;
  kind: Kind;
  received_on: string;
  amount: number;
  currency: string;
  way: string;
  waiver: boolean;
  description: string;
  origin: string;
  valuation: string;
  valuation_documents: boolean;
  claim_basis: string;
  claim_granted_on: string | null;
  claim_due_on: string | null;
  claim_regular: boolean;
  note: string;
  from_bank: boolean;
  receipt_id: number | null;
  receipt_number: string;
  small: boolean;
  created_at: string;
}

export interface DonationList {
  items: Donation[];
  total: number;
  years: number[];
  currency: string;
}

export interface Donor {
  id: number;
  member_id: number | null;
  member_no: string;
  name: string;
  address: string[];
  street: string;
  postcode: string;
  city: string;
  country: string;
  note: string;
  external: boolean;
  forgotten: boolean;
  anonymised: boolean;
  archived: boolean;
  donations: number;
  total: number;
  open: number;
}

export interface OpenDonor {
  donor_id: number;
  name: string;
  address_ok: boolean;
  count: number;
  total: number;
  in_kind: number;
  in_kind_total: number;
}

export interface ReceiptLine {
  donation_id: number | null;
  received_on: string;
  kind: string;
  amount: number;
  waiver: boolean;
}

export interface Receipt {
  id: number;
  number: string;
  year: number;
  kind: "money" | "in_kind" | "collective";
  donor_id: number;
  donor_name: string;
  donor_address: string;
  issued_on: string;
  period_start: string;
  period_end: string;
  total: number;
  currency: string;
  machine: boolean;
  status: "issued" | "cancelled";
  issued_by: string;
  cancelled_on: string | null;
  cancelled_by: string;
  cancel_reason: string;
  duplicates: number;
  last_duplicate_on: string | null;
  has_file: boolean;
  anonymised: boolean;
  lines: ReceiptLine[];
}

export interface Settings {
  issuer_name: string;
  issuer_name_shown: string;
  issuer_street: string;
  issuer_postcode: string;
  issuer_city: string;
  tax_office: string;
  tax_number: string;
  notice_kind: "exemption" | "60a";
  notice_date: string | null;
  notice_period: string;
  purposes: string;
  purposes_60a: string;
  fees_not_deductible: boolean;
  place: string;
  signer_name: string;
  signer_role: string;
  machine: boolean;
  machine_notified_on: string | null;
  has_facsimile: boolean;
  facsimile: { strokes: [number, number][][]; ratio: number } | null;
  warn_days: number;
  currency: string;
  euro: boolean;
  missing: string[];
  valid_until: string | null;
  days_left: number | null;
  can_issue: boolean;
  warn: boolean;
  machine_ready: boolean;
}

export interface BankRow {
  id: number;
  booked_on: string;
  amount: number;
  currency: string;
  counterparty: string;
  remittance: string;
  bookable: boolean;
  problem: string;
  maybe_fee: boolean;
  donors: Donor[];
  members: { id: number; name: string; member_no: string }[];
}
