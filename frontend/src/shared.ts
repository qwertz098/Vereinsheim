// The desktop app's folder for several computers (backend app/shared): whether this one works or only reads, asked
// again and again, because another computer can begin or finish at any time.
import { reactive, ref } from "vue";

import { api } from "./api";

export interface SharedChoice {
  id: string;
  computer: string;
  at: string;
}

export interface SharedState {
  folder: string;
  folder_problem: string;
  found: SharedChoice | null;
  left: boolean;
  mode: "off" | "working" | "reading";
  reason: "" | "busy" | "free" | "offline" | "arriving" | "conflict" | "key" | "too_new" | "empty";
  busy: "" | "start" | "join" | "take" | "release" | "choose" | "documents" | "leave";
  problem: string;
  unreachable: boolean;
  computer: string;
  other: { computer: string; since: string; seen: string; stale: boolean } | null;
  number: number;
  at: string;
  by: string;
  choices: SharedChoice[];
  own_choice: boolean;
  own_changed: string;
  waiting: number;
  replaced: number;
  readable: boolean;
  has_key: boolean;
}

const EVERY = 20_000;
const SOON = 1_000; // while a task runs

/** null until asked for the first time */
export const shared = ref<SharedState | null>(null);
/** what the page shows is older than the data: another computer's was taken over while somebody works here */
export const outdated = reactive({ page: false });
let shown = -1; // how often the data had been replaced when this page was loaded
let timer: ReturnType<typeof setTimeout> | undefined;
let running = false;

function apply(next: SharedState): void {
  const before = shared.value;
  shared.value = next;
  if (shown < 0) shown = next.replaced;
  // while a task runs the data may be replaced under the page; once it is done everything is read again
  if (next.replaced === shown || next.busy) return;
  if (next.mode === "reading" || before?.busy) window.location.reload();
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
  void refresh();
}

export function stopShared(): void {
  running = false;
  clearTimeout(timer);
  window.removeEventListener("focus", onFocus);
}

export async function ask(what: "start" | "join" | "take" | "release" | "choose" | "leave", body: object = {}): Promise<void> {
  apply(await api.post<SharedState>(`/shared/${what}`, body));
  await refresh();
}

export async function changeShared(body: { computer: string; readable: boolean }): Promise<void> {
  apply(await api.put<SharedState>("/shared", body));
  await refresh();
}
