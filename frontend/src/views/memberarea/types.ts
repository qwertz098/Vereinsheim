// The administration's view of the members' area (backend/app/memberarea/admin.py).
export const STATES = ["none", "invited", "active", "blocked"] as const;
export type State = (typeof STATES)[number];
export interface AccessRow {
  key: string;
  account_id: number | null;
  member_id: number;
  name: string;
  guardian: boolean;
  children: string[];
  email: string;
  state: State;
  password: boolean;
  last_used_at: string | null;
}
export interface AccessPage { total: number; items: AccessRow[]; counts: Record<State, number>; invitable: number }
export interface AreaSettings {
  link: boolean;
  login: boolean;
  self_service: boolean;
  min_age: number;
  link_days: number;
  proof: boolean;
  contact_email: string;
  mail_ready: boolean;
}
export interface LinkMade { name: string; path: string; expires_at: string | null; once: boolean }
