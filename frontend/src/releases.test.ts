// What waits before it goes out (releases.ts): the grace period in words, and a message that waits since a step on
// another page.
import { beforeEach, expect, it, vi } from "vitest";

import { api } from "./api";
import { i18n } from "./i18n";
import { modules } from "./modules";
import { duration, loadReleases, splitMinutes, waitingMessages, waitingRuns } from "./releases";
import { me, type Me } from "./session";

beforeEach(() => {
  i18n.global.locale.value = "en";
  Object.assign(modules, { fees: true, messages: true });
  me.value = { rights: ["fees", "messages"] } as unknown as Me;
});

it("says a grace period in the largest unit that fits, one day as 24 hours", () => {
  expect([90, 60, 1440, 2880].map(duration)).toEqual(["90 minutes", "1 hour", "24 hours", "2 days"]);
  expect(splitMinutes(1440)).toEqual({ n: 24, unit: "hours" });
});

const hold = (id: number, kind: string, extra = {}) => ({ kind, id: id * 10, title: "T", release: { id, state: "waiting", may_approve: true, ...extra } });

it("counts what this account may release, and names a message that waits since the last step", async () => {
  const items = [hold(1, "message"), hold(2, "run", { may_approve: false }), hold(3, "run", { state: "failed", may_approve: false })];
  vi.spyOn(api, "get").mockImplementation(async () => ({ items: [...items] }));
  expect(await loadReleases(true)).toBeUndefined(); // the first look: nothing is new
  expect([waitingMessages.value, waitingRuns.value]).toEqual([1, 1]);
  expect(await loadReleases(true)).toBeUndefined();
  items.push(hold(4, "message"));
  expect(await loadReleases(true)).toMatchObject({ id: 40 });
});
