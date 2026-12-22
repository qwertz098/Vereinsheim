// Shapes of the server's answers that several pages use.
export type Status = "upcoming" | "active" | "leaving" | "left" | "withdrawn";
export type GroupRole = "participant" | "coach" | "helper";
export type ContactKind = "guardian" | "emergency" | "other";

export interface FamilyRef {
  id: number;
  name: string;
}

export interface MemberRow {
  id: number;
  member_no: string | null;
  first_name: string;
  last_name: string;
  birth_date: string | null;
  age: number | null;
  city: string;
  phone: string;
  email: string;
  status: Status;
  paused: boolean; // the membership rests today
  family: FamilyRef | null;
  departments: string[];
  iban_masked: string;
}

export interface Contact {
  id?: number;
  kind: ContactKind;
  name: string;
  relation: string;
  phone: string;
  email: string;
  whatsapp_on: string | null;
  info_opt_out: boolean;
  receives_messages: boolean;
  notes: string;
}

export interface Member {
  id: number;
  member_no: string | null;
  first_name: string;
  last_name: string;
  birth_date: string | null;
  age: number | null;
  gender: string;
  street: string;
  postcode: string;
  city: string;
  country: string;
  phone: string;
  email: string;
  whatsapp_on: string | null;
  info_opt_out: boolean;
  language: string;
  joined_on: string;
  notice_on: string | null;
  left_on: string | null;
  withdrawn_on: string | null; // withdrawn before the membership began: it never took effect
  archived_on: string | null; // archived: hidden from lists, searches and messages (backend archive.py)
  retention_due: boolean; // archived and past the retention period: may be deleted for good
  status: Status;
  cancellation_id: number | null; // the signed cancellation behind notice_on/left_on/withdrawn_on
  earlier: { id: number; joined_on: string; notice_on: string | null; left_on: string }[];
  pauses: { id: number; first_day: string; last_day: string | null }[]; // when the membership rests (null: open)
  paused: boolean; // it rests today
  family: FamilyRef | null;
  account_holder: string;
  iban_masked: string;
  has_iban: boolean;
  /** account details that are no IBAN (clubs outside the euro), masked */
  account_masked: string;
  has_account_details: boolean;
  bic: string;
  mandate_ref: string | null;
  mandate_signed_on: string | null;
  /** what the next direct debit tells the bank about a change within the mandate (backend amendments.py) */
  mandate_amendment: AmendmentKind[];
  notes: string;
  departments: { id: number; department_id: number; department: string; joined_on: string; left_on: string | null }[];
  /** every group membership with its time; `current`: in the group today. Ended rows are the history. */
  groups: { id: number; group_id: number; group: string; role: GroupRole; since: string; until: string | null; current: boolean }[];
  contacts: Contact[];
}

export interface PersonRef {
  member_id: number;
  name: string;
  phone: string;
  email: string;
  source: "own" | "department" | "club";
}

export interface Contacts {
  contact: PersonRef | null;
  deputy: PersonRef | null;
  own_contact_member_id: number | null;
  own_deputy_member_id: number | null;
}

export interface Group {
  id: number;
  department_id: number | null;
  name: string;
  description: string;
  sort: number;
  members: number;
  coaches: number;
  contacts: Contacts;
}

export interface Department {
  id: number;
  name: string;
  description: string;
  sort: number;
  members: number;
  contacts: Contacts;
  groups: Group[];
}

export interface Structure {
  items: Department[];
  groups_without_department: Group[];
}

export interface Family {
  id: number;
  name: string;
  payer_member_id: number | null;
  notes: string;
  members: { id: number; first_name: string; last_name: string; status: Status }[];
}

export interface MemberHit {
  id: number;
  member_no: string | null;
  first_name: string;
  last_name: string;
  city: string;
  status: Status;
  family: FamilyRef | null;
}

/** SEPA amendment details of a debit: another reference, IBAN at the same bank, another account (SMNDA), creditor
 * identifier or name (backend amendments.KINDS) */
export type AmendmentKind = "mandate_ref" | "iban" | "account" | "creditor_id" | "creditor_name";
