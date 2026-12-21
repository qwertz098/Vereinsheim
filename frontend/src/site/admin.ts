// Small shared pieces of the website's administration pages.
import { ref } from "vue";

import { api } from "../api";
import type { Choice } from "../components/SearchSelect.vue";
import type { Status } from "./types";

export interface Structure {
  departments: { id: number; name: string }[];
  groups: { id: number; name: string; department_id: number | null }[];
}

export const structure = ref<Structure>({ departments: [], groups: [] });

export async function loadStructure(): Promise<Structure> {
  structure.value = await api.get<Structure>("/homepage/structure");
  return structure.value;
}

export function departmentChoices(): Choice[] {
  return structure.value.departments.map((d) => ({ id: d.id, label: d.name }));
}

/** A status decision names the version it was made on (`updated_at`): changed meanwhile, the server says so. */
export function setStatus(kind: "page" | "event" | "post", item: { id: number; updated_at: string }, status: Status, note = ""): Promise<unknown> {
  return api.post("/homepage/status", { kind, id: item.id, status, note, updated_at: item.updated_at });
}
