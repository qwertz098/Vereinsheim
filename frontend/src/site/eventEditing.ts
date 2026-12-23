// Editing one date of the calendar, the same for editors and coaches: its text, its photos and its attachments.
// Photos and attachments of a saved date are kept at once; files chosen for a new one follow when it is saved.
import { ref, shallowRef } from "vue";

import { eventDraft, eventPayload, type EventDraft, type NewFile } from "./drafts";
import type { EventDetail } from "./types";

export interface EventCalls {
  load(id: number): Promise<EventDetail>;
  /** `finish`: publish it (editors) or send it to the editors (coaches). */
  save(payload: Record<string, unknown>, item: EventDetail | null, finish: boolean): Promise<EventDetail>;
  attach(id: number, file: NewFile): Promise<EventDetail>;
  detach(id: number, attachmentId: number): Promise<EventDetail>;
}

export function useEventEditing(calls: EventCalls, today: string) {
  const draft = ref<EventDraft | null>(null);
  const item = shallowRef<EventDetail | null>(null);

  function show(e: EventDetail | null): void {
    item.value = e;
    draft.value = eventDraft(e, today);
  }
  async function open(id: number): Promise<void> {
    show(await calls.load(id));
  }
  function close(): void {
    item.value = null;
    draft.value = null;
  }

  async function save(finish: boolean): Promise<void> {
    if (!draft.value) return;
    const files = draft.value.files;
    // with files still to come it is published last, complete
    show(await calls.save(eventPayload(draft.value), item.value, finish && !files.length));
    if (!files.length) return;
    draft.value.files = files; // what cannot be uploaded stays in the list
    await upload();
    if (finish && item.value) show(await calls.save(eventPayload(draft.value), item.value, true));
  }

  async function upload(): Promise<void> {
    while (item.value && draft.value?.files[0]) {
      item.value = await calls.attach(item.value.id, draft.value.files[0]);
      draft.value.files = draft.value.files.slice(1);
    }
  }

  async function addFiles(files: NewFile[]): Promise<void> {
    if (!draft.value) return;
    draft.value.files = [...draft.value.files, ...files];
    if (item.value) await upload();
  }

  async function detach(attachmentId: number): Promise<void> {
    if (item.value) item.value = await calls.detach(item.value.id, attachmentId);
  }

  /** Its photos changed: take what the server knows now, keep what is being written. */
  async function refresh(): Promise<void> {
    if (item.value) item.value = await calls.load(item.value.id);
  }

  return { draft, item, show, open, close, save, addFiles, detach, refresh };
}
