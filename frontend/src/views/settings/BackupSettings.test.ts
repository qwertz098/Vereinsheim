// Walk-through of the whole app (Fable, 2026-12-22): with a key just set, the page still said beside "Back up now"
// that there is no key (the answer of the night before).
import { flushPromises, mount } from "@vue/test-utils";
import { expect, it, vi } from "vitest";

import { api } from "../../api";
import { i18n } from "../../i18n";
import BackupSettings from "./BackupSettings.vue";

const NO_KEY = { at: "2026-12-22T02:00:00+00:00", ok: false, code: "backup_no_key", text: "No backup key is set yet." };
const overview = (has_key: boolean, result = NO_KEY) => ({
  settings: { has_key, key_set_at: has_key ? NO_KEY.at : "", nightly: true, hour: 2, keep_daily: 14, keep_monthly: 12, folder: "/data/backups", folder_ok: true, repo_url: "",
    repo_branch: "b", repo_auth: "ssh", repo_user: "", has_token: false, ssh_public: "", repo_nightly: true },
  mail_note: "", backups: [], last_backup: null, last_repo: null, last_good_at: null, free_bytes: 1,
  job: { kind: "backup", running: false, started_at: "", finished_at: "", phase: "", done: 0, total: 0, download: "", result },
});

async function page(answer: object) {
  vi.spyOn(api, "get").mockImplementation((path: string) => Promise.resolve(path === "/backup" ? answer : { encrypted: true, waiting: 0 }) as never);
  const w = mount(BackupSettings, { global: { plugins: [i18n], stubs: { RouterLink: true } } });
  await flushPromises();
  return w;
}

it("no longer says that the key is missing once there is one", async () => {
  i18n.global.locale.value = "en";
  expect((await page(overview(false))).text()).toContain(NO_KEY.text);
  expect((await page(overview(true))).text()).not.toContain(NO_KEY.text);
  // every other answer of the last job stays
  const other = { ...NO_KEY, code: "backup_folder", text: "The folder cannot be written." };
  expect((await page(overview(true, other))).text()).toContain(other.text);
});
