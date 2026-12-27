// Shapes of the message commands (backend/app/messages.py, jobs.py).
import type { Release, Way } from "../../releases";

export type Channel = "email" | "whatsapp";
export type Route = "both" | "email" | "whatsapp" | "whatsapp_else_email";
export type Kind = "info" | "duty";
export type AudienceKind = "members" | "group" | "department" | "club";

export interface Job {
  id: number;
  status: "queued" | "running" | "done" | "cancelled" | "interrupted" | "failed";
  total: number;
  done: number;
  failed: number;
  error: string;
  error_code: string;
  finished_at: string | null;
  elsewhere: boolean; // cut off on another computer (desktop app with a shared folder)
}

export interface Person {
  key: string;
  member_id: number | null;
  contact_id: number | null;
  name: string;
  about: string[];
  email: string;
  whatsapp: string;
  missing: string[];
  reachable: boolean;
}

export interface Preview {
  people: Person[];
  audience_names: string[];
  email_count: number;
  whatsapp_count: number;
  unreachable: number;
  whatsapp_mode: "links" | "api";
  email_ready: boolean;
  whatsapp_ready: boolean;
  warnings: string[];
  blocking: string[];
  release_way: Way; // sending leads to a release or a grace period first
  release_minutes: number;
}

export interface Recipient {
  id: number;
  member_id: number | null;
  name: string;
  about: string;
  channel: Channel;
  address: string;
  status: "pending" | "sending" | "sent" | "failed" | "skipped" | "unsure" | "open" | "opened" | "done";
  error: string;
  sent_at: string | null;
  text: string; // their own text to send by hand (payment requests), "" otherwise
  link_text: boolean;
}

export interface Message {
  id: number;
  created_at: string;
  created_by: string;
  audience_kind: AudienceKind;
  audience_names: string[];
  channels: Channel[];
  route: Route;
  kind: Kind;
  whatsapp_mode: "" | "links" | "api";
  subject: string;
  body_cleared: boolean;
  counts: Record<string, number>;
  total: number;
  job: Job | null;
  release: Release | null;
}

export interface MessageFile {
  id: number;
  number: number;
  name: string;
  media_type: string;
  size: number;
  in_text: boolean; // a picture the text shows; the others are attached
}

export interface MessageDetail extends Message {
  body: string;
  body_html: string; // as it looks in an e-mail, "" with own_texts
  files: MessageFile[];
  editable: boolean; // it waits, and its text can still be changed
  own_texts: boolean; // everyone gets their own text (payment requests, reminders)
  whatsapp_text: string;
  link_text: boolean;
  unsure: number;
  eta_seconds: number | null;
  recipients: Recipient[];
}

/** The link that opens a WhatsApp chat, with the text filled in when it is short enough for an address. */
export function waLink(address: string, text: string, withText: boolean): string {
  const digits = address.replace(/[^0-9]/g, "");
  return withText && text ? `https://wa.me/${digits}?text=${encodeURIComponent(text)}` : `https://wa.me/${digits}`;
}

export const jobActive = (job: Job | null): boolean => !!job && (job.status === "queued" || job.status === "running");
