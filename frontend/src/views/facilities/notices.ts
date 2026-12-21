// What waits in the halls (requests, items overdue, keys of members who leave): a badge in the navigation.
import { reactive } from "vue";

import { api } from "../../api";
import { modules } from "../../modules";
import type { Notices } from "./types";

export const facilityNotices = reactive<Notices>({ requests: 0, overdue: 0, keys_to_collect: 0 });

export async function loadFacilityNotices(): Promise<void> {
  if (!modules.facilities) {
    Object.assign(facilityNotices, { requests: 0, overdue: 0, keys_to_collect: 0 });
    return;
  }
  Object.assign(facilityNotices, await api.get<Notices>("/facilities/notices"));
}
