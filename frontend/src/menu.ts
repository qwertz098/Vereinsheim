// The administration's menu: every page with the right and the module it needs, and its group. The menu
// (components/AdminMenu.vue) and the first page after signing in (router.ts, startPage) both follow this list.
import { modules } from "./modules";
import { can } from "./session";

export type GroupKey = "members" | "money" | "sport" | "club" | "communication";
export interface MenuEntry {
  /** name of the route, first part of its address after /admin/, and key of its text under "nav" */
  key: string;
  right: string; // the same as the route's (menu.test.ts)
  module?: string;
}
export interface MenuGroup {
  key: GroupKey | null; // null: entries that stand directly in the menu
  entries: MenuEntry[];
}

const own = (key: string): MenuEntry => ({ key, right: key, module: key }); // right and module of the same name
export const MENU: { key: GroupKey; entries: MenuEntry[] }[] = [
  { key: "members", entries: [
    { key: "members", right: "members.read" }, { key: "families", right: "members.read" }, { key: "structure", right: "members.read" },
    { key: "portal", right: "members", module: "portal" }, { key: "consents", right: "members" }, own("memberarea")] },
  { key: "money", entries: [own("fees"), own("pettycash"), own("coachpay"), own("donations")] },
  { key: "sport", entries: [own("attendance"), own("training"), own("competitions"), own("badges"), own("facilities"), own("qualifications")] },
  { key: "club", entries: [
    { key: "assembly", right: "assembly.minutes", module: "assembly" }, own("workhours"), own("honours"),
    { key: "guides", right: "members" },
    { key: "documents", right: "documents.search" }, // only while something there can be found (docslink/search.py)
    { key: "reports", right: "statistics", module: "exports" }] },
  { key: "communication", entries: [own("messages"), { key: "mail", right: "club", module: "mail" }, own("homepage")] },
];
export const SETTINGS: MenuEntry = { key: "settings", right: "any" };

/** Up to this many pages (without the settings) stand side by side without groups. */
export const PLAIN_ENTRIES = 6;

const visible = (e: MenuEntry): boolean => can(e.right) && (!e.module || !!modules[e.module]);

/** The pages this account sees, without the settings (they are always there). */
export const visibleEntries = (): MenuEntry[] => MENU.flatMap((g) => g.entries).filter(visible);

/** The menu as shown: a few pages plainly, more of them in groups; a group with one page is that page. */
export function menuGroups(): MenuGroup[] {
  const entries = visibleEntries();
  if (entries.length <= PLAIN_ENTRIES) return entries.length ? [{ key: null, entries }] : [];
  return MENU.map((g) => ({ key: g.key, entries: g.entries.filter(visible) }))
    .filter((g) => g.entries.length)
    .map((g) => (g.entries.length > 1 ? g : { key: null, entries: g.entries }));
}
