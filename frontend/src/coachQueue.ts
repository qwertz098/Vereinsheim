// Attendance entered on the coach's phone while there is no network waits here until it can be sent
// (decisions 2026-12-21). Kept small and safe: an item holds what the server needs to save it again – group, day,
// session or schedule, the phone's key of a session it added, member ids and statuses – never names or anything else
// about people, and it is cleared when the link is forgotten or replaced. Saving is idempotent on the server, so
// sending an item twice (a reply lost on the way back) does no harm; for one session only the newest state waits
// (`merge`).

export type Status = "present" | "excused" | "absent";

export interface QueuedSave {
  group_id: number;
  day: string;
  session_id?: number | null;
  schedule_id?: number | null;
  client_key?: string | null;
  start_time?: string;
  end_time?: string;
  cancelled?: boolean;
  entries: { member_id: number; status: Status | null }[];
}

/** One item per session: the same session (record, plan and day, or the phone's key) is one key. */
export function queueKey(item: QueuedSave): string {
  if (item.client_key) return `k:${item.group_id}:${item.client_key}`;
  if (item.session_id) return `s:${item.session_id}`;
  return `p:${item.group_id}:${item.schedule_id ?? ""}:${item.day}`;
}

/** The queue with `item` added: a waiting item of the same session takes the newer entries and flags. */
export function merge(queue: QueuedSave[], item: QueuedSave): QueuedSave[] {
  const key = queueKey(item);
  const old = queue.find((q) => queueKey(q) === key);
  if (!old) return [...queue, item];
  const entries = new Map(old.entries.map((e) => [e.member_id, e]));
  for (const e of item.entries) entries.set(e.member_id, e);
  const merged: QueuedSave = { ...old, ...item, entries: [...entries.values()] };
  return queue.map((q) => (queueKey(q) === key ? merged : q));
}

/** Send what waits, in order. Stops at the first item the network does not take (still offline); an item the server
 * refuses (too old by now, no longer the coach's group) is dropped and reported. */
export async function flushWith(
  queue: QueuedSave[],
  send: (item: QueuedSave) => Promise<void>,
  offline: (err: unknown) => boolean,
): Promise<{ left: QueuedSave[]; sent: number; refused: QueuedSave[] }> {
  const left = [...queue];
  const refused: QueuedSave[] = [];
  let sent = 0;
  while (left.length) {
    const item = left[0]!;
    try {
      await send(item);
      sent += 1;
    } catch (err) {
      if (offline(err)) break;
      refused.push(item);
    }
    left.shift();
  }
  return { left, sent, refused };
}

// --- storage (IndexedDB; without it the queue lives as long as the page) ----------------------------------------------

const DB = "vh-coach";
const STORE = "queue";
const KEY = "items";
let memory: QueuedSave[] = [];

function open(): Promise<IDBDatabase | null> {
  return new Promise((resolve) => {
    try {
      const req = indexedDB.open(DB, 1);
      req.addEventListener("upgradeneeded", () => req.result.createObjectStore(STORE));
      req.addEventListener("success", () => resolve(req.result));
      req.addEventListener("error", () => resolve(null));
    } catch {
      resolve(null);
    }
  });
}

export async function loadQueue(): Promise<QueuedSave[]> {
  const db = await open();
  if (!db) return memory;
  return new Promise((resolve) => {
    const req = db.transaction(STORE).objectStore(STORE).get(KEY);
    req.addEventListener("success", () => resolve((req.result as QueuedSave[] | undefined) ?? []));
    req.addEventListener("error", () => resolve([]));
  });
}

export async function storeQueue(items: QueuedSave[]): Promise<void> {
  memory = items;
  const db = await open();
  if (!db) return;
  await new Promise<void>((resolve) => {
    const tx = db.transaction(STORE, "readwrite");
    if (items.length) tx.objectStore(STORE).put(items, KEY);
    else tx.objectStore(STORE).delete(KEY);
    tx.addEventListener("complete", () => resolve());
    tx.addEventListener("error", () => resolve());
  });
}

export async function clearQueue(): Promise<void> {
  await storeQueue([]);
}
