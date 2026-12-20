// Departments and groups to choose from in the mail forms.
import { ref } from "vue";

import { api } from "../../api";
import type { Structure } from "../../types";

export interface Option {
  id: number;
  name: string;
}

export function useStructure() {
  const departments = ref<Option[]>([]);
  const groups = ref<Option[]>([]);
  async function loadStructure(): Promise<void> {
    const s = await api.get<Structure>("/departments");
    departments.value = s.items.map((d) => ({ id: d.id, name: d.name }));
    groups.value = [
      ...s.items.flatMap((d) => d.groups.map((g) => ({ id: g.id, name: `${d.name} · ${g.name}` }))),
      ...s.groups_without_department.map((g) => ({ id: g.id, name: g.name })),
    ];
  }
  return { departments, groups, loadStructure };
}
