// The guided procedure somebody left through a link in one of its steps: the administration shows a way back until
// they return (GuideRun.vue) or close it. For this window only; the run itself is kept on the server.
import { ref } from "vue";

export interface OpenGuide {
  id: number;
  step: string;
  title: string;
}
const KEY = "vh-guide";
function stored(): OpenGuide | null {
  try {
    return JSON.parse(sessionStorage.getItem(KEY) ?? "null") as OpenGuide | null;
  } catch {
    return null; // no storage in this browser window
  }
}
export const openGuide = ref<OpenGuide | null>(stored());
export function keepGuide(guide: OpenGuide | null): void {
  openGuide.value = guide;
  try {
    if (guide) sessionStorage.setItem(KEY, JSON.stringify(guide));
    else sessionStorage.removeItem(KEY);
  } catch {
    // only lost on a reload
  }
}
