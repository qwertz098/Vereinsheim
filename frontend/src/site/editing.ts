// What the editing components need from where they run: the administration (editors) or a coach's link. Both offer
// the same functions through different commands (admin: /homepage/…, coach: /public/homepage/coach/… with token).
import { api } from "../api";
import type { MemberHit } from "../types";
import { readDataUrl } from "./resize";
import type { GroupChoice, People, Person, Photo, PhotoChange } from "./types";

export interface PhotoMeta {
  caption: string;
  no_people: boolean;
  member_ids: number[];
  group_ids: number[];
}

/** What a photo belongs to: a post, a date, or nothing (pictures of pages). */
export type PhotoOwner = { post_id: number } | { event_id: number } | null;

export interface Editing {
  /** Members by name for the member picker (names, groups, consent to photos on the website). */
  people(q: string): Promise<{ items: MemberHit[] }>;
  /** Groups whose members may be tagged. */
  groups(): Promise<GroupChoice[]>;
  preview(text: string): Promise<string>;
  /** Where the editor shows a photo of the Markdown text (`photo:<id>`); null: shown as its text. */
  photoSrc(id: number): string | null;
  picture(photo: Photo, size: "thumb" | "large"): Promise<string>;
  uploadPhoto(owner: PhotoOwner, large: string, meta: PhotoMeta): Promise<Photo>;
  updatePhoto(id: number, change: PhotoChange): Promise<Photo>;
  deletePhoto(id: number): Promise<void>;
}

/** The person as the member picker shows it: groups and whether they agreed to photos on the website. */
export function personHit(p: Person): MemberHit & Person {
  return { ...p, status: "active", family: null } as MemberHit & Person;
}

export const adminEditing: Editing = {
  people: async (q) => ({ items: (await api.get<People>("/homepage/people", { q })).items.map(personHit) }),
  groups: async () =>
    (await api.get<{ groups: { id: number; name: string; department_name: string }[] }>("/homepage/structure")).groups.map((g) => ({
      id: g.id,
      title: g.department_name ? `${g.name} (${g.department_name})` : g.name,
    })),
  preview: async (text) => (await api.post<{ html: string }>("/homepage/preview", { text })).html,
  photoSrc: (id) => `/api/v1/homepage/photos/${id}/file?size=large`,
  picture: async (photo, size) => (size === "thumb" ? photo.thumb_url : photo.large_url),
  uploadPhoto: (owner, large, meta) => api.post<Photo>("/homepage/photos", { large, ...meta, ...owner }),
  updatePhoto: (id, change) => api.patch<Photo>(`/homepage/photos/${id}`, change),
  deletePhoto: async (id) => {
    await api.del(`/homepage/photos/${id}`);
  },
};

export function coachEditing(auth: { token: string; pin: string }, groups: () => GroupChoice[]): Editing {
  const urls = new Map<string, string>();
  return {
    people: async (q) => ({ items: (await api.post<People>("/public/homepage/coach/people", { ...auth, q })).items.map(personHit) }),
    groups: async () => groups(),
    preview: async (text) => (await api.post<{ html: string }>("/public/homepage/coach/preview", { ...auth, text })).html,
    photoSrc: () => null,
    // The picture comes with the token in the body, never in an address; kept as a data URL for this page (the
    // CSP allows pictures from this site and data: URLs only).
    async picture(photo, size) {
      const key = `${photo.id}-${size}`;
      const known = urls.get(key);
      if (known) return known;
      const response = await fetch("/api/v1/public/homepage/coach/photo/file", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Vereinsheim": "1" },
        body: JSON.stringify({ ...auth, id: photo.id, size }),
      });
      if (!response.ok) return "";
      const url = await readDataUrl(await response.blob());
      urls.set(key, url);
      return url;
    },
    uploadPhoto: (owner, large, meta) => api.post<Photo>("/public/homepage/coach/photo/upload", { ...auth, large, ...meta, ...owner }),
    updatePhoto: (id, change) => api.post<Photo>("/public/homepage/coach/photo/update", { ...auth, id, ...change }),
    deletePhoto: async (id) => {
      await api.post("/public/homepage/coach/photo/delete", { ...auth, id });
    },
  };
}

/** Markdown that shows a club photo in a text; brackets and backslashes in the caption would end its text early. */
export function photoMarkdown(caption: string, id: number): string {
  return `![${caption.replace(/[[\]\\]/g, (c) => `\\${c}`)}](photo:${id})`;
}
