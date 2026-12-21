// The public demo (server with VH_DEMO=1): what the banner shows, the visitors' reset, and a fresh start when the
// demo was reset meanwhile (by the night's reset or another visitor).
import { reactive, ref } from "vue";

import { api, whenDemoStamp } from "./api";

export interface DemoInfo {
  demo: boolean;
  lang: string;
  last_reset: string | null;
  next_reset: string | null;
  reset_in_seconds: number;
}

export const demo = reactive<DemoInfo & { wasReset: boolean }>({
  demo: false,
  lang: "",
  last_reset: null,
  next_reset: null,
  reset_in_seconds: 0,
  wasReset: false,
});

const NOTE = "vh-demo-was-reset";
const ACK = "vh-demo-forms-understood";

/** Public forms of the demo stay hidden until the visitor has read that nothing real belongs there. */
export const formsUnderstood = ref(sessionStorage.getItem(ACK) === "1");
export function understandForms(): void {
  sessionStorage.setItem(ACK, "1");
  formsUnderstood.value = true;
}
let known = "";

/** Back to the first page with a note: everything shown so far belongs to the club before the reset. */
export function startAgain(): void {
  sessionStorage.setItem(NOTE, "1");
  window.location.assign(window.location.pathname.startsWith("/admin") ? "/admin" : "/");
}

whenDemoStamp((stamp) => {
  if (known && stamp !== known) startAgain();
  known = stamp;
});

export async function loadDemo(): Promise<void> {
  Object.assign(demo, await api.get<DemoInfo>("/public/demo"));
  if (demo.last_reset) known = known || demo.last_reset;
  if (sessionStorage.getItem(NOTE)) {
    sessionStorage.removeItem(NOTE);
    demo.wasReset = demo.demo;
  }
}

export async function resetDemo(): Promise<void> {
  await api.post<DemoInfo>("/public/demo/reset");
  startAgain();
}
