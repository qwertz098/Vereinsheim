// The club's structure as the pages need it: one list of groups with "Department › Group" labels.
import { computed, type Ref } from "vue";

import type { Structure } from "./types";

export interface Option {
  id: number;
  label: string;
}

export function groupOptions(structure: Ref<Structure | null>) {
  return computed<Option[]>(() => [
    ...(structure.value?.items.flatMap((dep) => dep.groups.map((g) => ({ id: g.id, label: `${dep.name} › ${g.name}` }))) ?? []),
    ...(structure.value?.groups_without_department.map((g) => ({ id: g.id, label: g.name })) ?? []),
  ]);
}

export function departmentOptions(structure: Ref<Structure | null>) {
  return computed<Option[]>(() => structure.value?.items.map((d) => ({ id: d.id, label: d.name })) ?? []);
}
