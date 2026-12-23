// What waits before it goes out: fee runs with direct debits and messages to many (backend app/releases.py). The way,
// the grace period in words, and what waits for somebody as numbers for the menu.
import { computed, reactive } from "vue";

import { api } from "./api";
import { i18n } from "./i18n";
import { modules } from "./modules";
import { can } from "./session";

export type Way = "none" | "delay" | "approval" | "both";
export const WAYS: Way[] = ["none", "delay", "approval", "both"];

export interface Release {
  id: number;
  state: "waiting" | "counting" | "released" | "withdrawn" | "failed";
  way: Way;
  minutes: number;
  created_at: string;
  created_by: string;
  approved_at: string | null;
  approved_by: string;
  due_at: string | null;
  error: string;
  may_approve: boolean;
  other_person: boolean;
  collection_date: string | null;
  due_on: string | null;
}

/** Nothing has gone out yet, and it will: for somebody's release or the end of the grace period. */
export const isHeld = (r: Release | null | undefined): r is Release => !!r && (r.state === "waiting" || r.state === "counting");

const UNITS = [["days", 1440], ["hours", 60], ["minutes", 1]] as const;
export type Unit = (typeof UNITS)[number][0];
export const MINUTES: Record<Unit, number> = { days: 1440, hours: 60, minutes: 1 };

/** The largest unit that makes a whole number of it. One day stays "24 hours": it is no calendar day. */
export function splitMinutes(minutes: number): { n: number; unit: Unit } {
  const [unit, size] = UNITS.find(([name, all]) => minutes % all === 0 && !(name === "days" && minutes === all)) ?? UNITS[2];
  return { n: minutes / size, unit };
}

export function duration(minutes: number): string {
  const { n, unit } = splitMinutes(minutes);
  return i18n.global.t(`releases.${unit}`, { n }, n);
}

/** The state in a list: "waits for release", "goes out on …". */
export function heldText(r: Release): string {
  const { t, d } = i18n.global;
  return r.state === "counting" && r.due_at ? t("releases.goesOn", [d(new Date(r.due_at), "datetime")]) : t("releases.waits");
}

export interface Waiting {
  kind: "run" | "message";
  id: number;
  title: string;
  release: Release;
}
const waiting = reactive({ items: [] as Waiting[] });
const forSomebody = (kind: Waiting["kind"]) => waiting.items.filter((x) => x.kind === kind && (x.release.may_approve || x.release.state === "failed")).length;
/** What this account can release, and fee runs whose release failed: the numbers in the menu. */
export const waitingRuns = computed(() => forSomebody("run"));
export const waitingMessages = computed(() => forSomebody("message"));

let loaded = false;
/** Loads what waits. After a change on the page (`changed`) it returns a message that waits since: many pages send
 * messages (payment requests, invitations, reminders), and none of them has gone out yet. */
export async function loadReleases(changed = false): Promise<Waiting | undefined> {
  const asks = (modules.fees && can("fees")) || (modules.messages && can("messages"));
  const before = new Set(waiting.items.map((x) => x.release.id));
  const known = loaded;
  waiting.items = asks ? (await api.get<{ items: Waiting[] }>("/releases")).items : [];
  loaded = true;
  return changed && known ? waiting.items.findLast((x) => x.kind === "message" && !before.has(x.release.id)) : undefined;
}
