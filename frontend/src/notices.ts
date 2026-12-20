// What waits for the board, shown as a badge in the navigation (now: draft fee runs of ended periods, also automatic
// ones). A notice can be put off until tomorrow ("Later"); that is kept in this browser only (localStorage).
import { computed, reactive } from "vue";

import { api } from "./api";
import { todayIso } from "./dates";
import { modules } from "./modules";

const LATER_KEY = "vh.feeNotices.later";

export const feeNotices = reactive({ drafts: 0, auto_drafts: 0, draft_ids: [] as number[] });

function readLater(): Record<string, string> {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(LATER_KEY) ?? "{}");
    return value && typeof value === "object" ? (value as Record<string, string>) : {};
  } catch {
    return {};
  }
}

// run id -> the day it was put off; it shows again the next day
const later = reactive<Record<string, string>>(readLater());

export const isPutOff = (id: number): boolean => later[String(id)] === todayIso();

export function putOff(id: number): void {
  later[String(id)] = todayIso();
  // forget old entries, so the store does not grow
  for (const key of Object.keys(later)) if (later[key] !== todayIso()) delete later[key];
  localStorage.setItem(LATER_KEY, JSON.stringify(later));
}

/** Drafts waiting that have not been put off today: the number on the badge. */
export const waitingDrafts = computed(() => feeNotices.draft_ids.filter((id) => !isPutOff(id)).length);

export async function loadFeeNotices(): Promise<void> {
  if (!modules.fees) {
    Object.assign(feeNotices, { drafts: 0, auto_drafts: 0, draft_ids: [] });
    return;
  }
  Object.assign(feeNotices, await api.get<{ drafts: number; auto_drafts: number; draft_ids: number[] }>("/fees/notices"));
}
