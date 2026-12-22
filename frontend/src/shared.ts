// The desktop app's folder for several computers (backend app/shared): whether this one works or only reads, asked
// again and again, because another computer can begin or finish at any time.
import { reactive, ref } from "vue";

import { api } from "./api";

export interface SharedChoice {
  id: string;
  computer: string;
  at: string;
  changes: number | null; // since this computer took data over; null: not known
  changed_at: string;
}

type Reason = "" | "busy" | "free" | "offline" | "arriving" | "conflict" | "key" | "too_new" | "damaged" | "empty";

export interface SharedState {
  folder: string;
  folder_problem: string;
  found: SharedChoice | null;
  left: boolean;
  mode: "off" | "working" | "reading";
  reason: Reason;
  busy: "" | "start" | "join" | "take" | "release" | "choose" | "documents" | "leave";
  problem: string;
  problem_code: string;
  unreachable: boolean;
  held: Reason; // while working: why this computer's changes do not go into the folder
  computer: string;
  other: { computer: string; since: string; seen: string; stale: boolean; clock: boolean } | null;
  number: number;
  at: string;
  by: string;
  choices: SharedChoice[];
  own_choice: boolean;
  own_changed: string;
  own_changes: number;
  waiting: number;
  unsent: string[];
  unsent_count: number;
  replaced: number;
  readable: boolean;
  has_key: boolean;
  min_key: number;
}

const EVERY = 20_000;
const SOON = 1_000; // while a task runs
const IDLE = 60_000; // nobody touched the page for so long: it may be loaded again by itself

/** null until asked for the first time */
export const shared = ref<SharedState | null>(null);
/** what the page shows is older than the data: another computer's was taken over while somebody works here */
export const outdated = reactive({ page: false });
let shown = -1; // how often the data had been replaced when this page was loaded
let timer: ReturnType<typeof setTimeout> | undefined;
let running = false;
let touched = 0;
const touch = (): void => void (touched = Date.now());
const TOUCHES = ["pointerdown", "keydown", "wheel", "touchmove"] as const;

function apply(next: SharedState): void {
  const before = shared.value;
  shared.value = next;
  if (shown < 0) shown = next.replaced;
  // while a task runs the data may be replaced under the page; once it is done everything is read again
  if (next.replaced === shown || next.busy) return;
  // somebody who is reading or searching keeps the page until it is left alone or the button is pressed
  if (before?.busy || (next.mode === "reading" && (document.hidden || Date.now() - touched > IDLE))) window.location.reload();
  else outdated.page = true;
}

export async function refresh(): Promise<void> {
  clearTimeout(timer);
  try {
    apply(await api.get<SharedState>("/shared"));
  } catch {
    // the program is closing or starting again
  }
  clearTimeout(timer);
  if (running) timer = setTimeout(refresh, shared.value?.busy ? SOON : EVERY);
}

const onFocus = (): void => void refresh();

export function followShared(): void {
  running = true;
  window.addEventListener("focus", onFocus);
  for (const name of TOUCHES) window.addEventListener(name, touch, { passive: true });
  void refresh();
}

export function stopShared(): void {
  running = false;
  clearTimeout(timer);
  window.removeEventListener("focus", onFocus);
  for (const name of TOUCHES) window.removeEventListener(name, touch);
}

export async function ask(what: "start" | "join" | "take" | "release" | "choose" | "leave", body: object = {}): Promise<void> {
  apply(await api.post<SharedState>(`/shared/${what}`, body));
  await refresh();
}

export async function changeShared(body: { computer: string; readable: boolean }): Promise<void> {
  apply(await api.put<SharedState>("/shared", body));
  await refresh();
}
