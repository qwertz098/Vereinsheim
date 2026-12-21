// The club's groups for the attendance pages (from the structure: departments with groups, groups on their own).
import { api } from "../../api";

export interface GroupChoice {
  id: number;
  name: string;
}

interface Structure {
  items: { name: string; groups: { id: number; name: string }[] }[];
  groups_without_department: { id: number; name: string }[];
}

export async function loadGroups(): Promise<GroupChoice[]> {
  const s = await api.get<Structure>("/departments");
  return [
    ...s.items.flatMap((d) => d.groups.map((g) => ({ id: g.id, name: `${g.name} (${d.name})` }))),
    ...s.groups_without_department.map((g) => ({ id: g.id, name: g.name })),
  ];
}

/** The month of a day ("2026-12-21" → "2026-12") and the month before or after. */
export function shiftMonth(month: string, by: number): string {
  const [y, m] = month.split("-").map(Number) as [number, number];
  const d = new Date(Date.UTC(y, m - 1 + by, 1));
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}
