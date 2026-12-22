// Shapes of the mail module's answers (backend/app/mailcommands.py).
export type Level = "club" | "department" | "group";
export type Role = "participant" | "coach" | "helper";

export interface MailStatus {
  configured: boolean;
  server: "ready" | "rights_old" | "setup" | "restart" | "unreachable" | "unauthorized" | "no_credentials" | "weak_secret" | "not_configured";
  server_text: string;
  own_account: boolean;
  stalwart_version: string;
  server_version: string;
  version_warning: string;
  addresses: number;
  lists: number;
  mailboxes: number;
  last_sync_at: string;
  last_sync_ok: boolean | null;
  failures: number;
  pending_changes: boolean;
}

export interface MailSettings {
  domain: string;
  hostname: string;
  domain_from_env: boolean;
  api_url: string;
  api_account: string;
  outgoing: "relay" | "direct";
  relay_host: string;
  relay_port: number;
  relay_tls: "starttls" | "tls";
  relay_user: string;
  relay_secret_set: boolean;
  send_via_own: boolean;
  sender_local: string;
  default_quota_mb: number;
  lock_when_left: boolean;
  auto_sync: boolean;
}

export interface FunctionAddress {
  id: number;
  address: string;
  local: string;
  kind: Level | "function";
  ref_id: number | null;
  ref_name: string;
  who: "contact" | "deputy" | "both";
  member_ids: number[];
  member_names: string[];
  board: boolean;
  description: string;
  recipients: string[];
  external: string[];
  warnings: string[];
}

export interface MailList {
  id: number;
  address: string;
  local: string;
  kind: Level;
  ref_id: number | null;
  ref_name: string;
  roles: Role[];
  include_contacts: boolean;
  duty: boolean;
  allow_contacts: boolean;
  allow_board: boolean;
  allow_members: boolean;
  extra_senders: string[];
  description: string;
  recipients: number;
  senders: string[];
  warnings: string[];
}

export interface Mailbox {
  member_id: number;
  member_name: string;
  member_status: "current" | "left" | "deleted";
  address: string;
  local: string;
  quota_mb: number;
  locked: boolean;
  locked_effective: boolean;
  on_server: "active" | "locked" | "missing" | "unknown";
  created_at: string;
}

export interface Boxes {
  items: Mailbox[];
  orphans: string[];
  server_error: string;
  host: string;
}

export interface ChangeRec {
  area: string;
  action: string;
  name: string;
  detail: string;
  error?: string;
}

export interface SyncEntry {
  at: string;
  until: string;
  repeats: number;
  actor: string;
  ok: boolean;
  changes: ChangeRec[];
  failed: ChangeRec[];
  error: string;
}

export interface DnsRecord {
  type: string;
  name: string;
  value: string;
  note: string;
  from_server: boolean;
}

/** The same rule as the server (mailrules.slug): German umlauts as ae/oe/ue/ss, other accents dropped. */
export function slug(name: string, sep = "-"): string {
  const german: Record<string, string> = { ä: "ae", ö: "oe", ü: "ue", Ä: "Ae", Ö: "Oe", Ü: "Ue", ß: "ss" };
  const text = name
    .replace(/[äöüÄÖÜß]/g, (c) => german[c] ?? c)
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, sep);
  const trimmed = text.split(sep).filter(Boolean).join(sep).slice(0, 64);
  return trimmed || "x";
}

export async function copy(text: string): Promise<void> {
  await navigator.clipboard?.writeText(text).catch(() => undefined);
}
