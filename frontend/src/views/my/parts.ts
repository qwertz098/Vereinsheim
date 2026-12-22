// Pages other modules add to the members' area. The key is the module's, as registered on the server
// (memberarea/access.py, `part`): the page shows only while the server names it, with the people it has something for.
// Its tab is called `my.tabs.<key>`. Its component gets `people`; so does `block`, a short piece for the start page
// (the next training, say). Both ask their own commands with access="member" under /public/my/<key>/.
import type { Component } from "vue";

export interface Part {
  page: () => Promise<{ default: Component }>;
  block?: () => Promise<{ default: Component }>;
}
export const PARTS: Record<string, Part> = {
  attendance: { page: () => import("./MyTraining.vue"), block: () => import("./NextTraining.vue") },
  competitions: { page: () => import("./MyResults.vue") },
  badges: { page: () => import("./MyBadges.vue") },
};
