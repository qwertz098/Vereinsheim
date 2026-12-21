// Forms of the editing pages and what the server takes from them.
import type { EventItem, PostItem } from "./types";

export interface EventDraft {
  title: string;
  start_date: string;
  start_time: string;
  end_date: string;
  end_time: string;
  place: string;
  body: string;
  department_id: number | null;
  members_only: boolean;
  contact_member_id: number | null;
  contact_name: string;
  contact_public: boolean;
  contact_text: string;
  attachment?: string; // a new attachment as a data URL; "" removes it
  attachment_name: string;
}

export function eventDraft(e: EventItem | null, today: string): EventDraft {
  return {
    title: e?.title ?? "",
    start_date: e?.start_date ?? today,
    start_time: e?.start_time ?? "",
    end_date: e?.end_date ?? "",
    end_time: e?.end_time ?? "",
    place: e?.place ?? "",
    body: e?.body ?? "",
    department_id: e?.department_id ?? null,
    members_only: e?.members_only ?? false,
    contact_member_id: e?.contact_member_id ?? null,
    contact_name: e?.contact_name ?? "",
    contact_public: e?.contact_public ?? false,
    contact_text: e?.contact_text ?? "",
    attachment_name: e?.attachment_name ?? "",
  };
}

export function eventPayload(d: EventDraft): Record<string, unknown> {
  return {
    title: d.title,
    start_date: d.start_date,
    start_time: d.start_time || null,
    end_date: d.end_date || null,
    end_time: d.start_time && d.end_time ? d.end_time : null,
    place: d.place,
    body: d.body,
    department_id: d.department_id,
    members_only: d.members_only,
    contact_member_id: d.contact_member_id,
    contact_text: d.contact_text,
    ...(d.attachment !== undefined ? { attachment: d.attachment, attachment_name: d.attachment_name } : {}),
  };
}

export interface PostDraft {
  title: string;
  summary: string;
  body: string;
  post_date: string;
  department_id: number | null;
  event_id: number | null;
  cover_photo_id: number | null;
  page_id: number | null; // the page it lives under (its address); null: its department's page, else the blog page
  page_ids: number[];
}

export function postDraft(p: PostItem | null, today: string): PostDraft {
  return {
    title: p?.title ?? "",
    summary: p?.summary ?? "",
    body: p?.body ?? "",
    post_date: p?.post_date ?? today,
    department_id: p?.department_id ?? null,
    event_id: p?.event_id ?? null,
    cover_photo_id: p?.cover_photo_id ?? null,
    page_id: p?.page_id ?? null,
    page_ids: p?.page_ids ?? [],
  };
}
