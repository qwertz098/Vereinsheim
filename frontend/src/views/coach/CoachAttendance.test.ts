// Regression of the review of the members' area's trainings (Fable, 2026-12-22): who told ahead is not marked present.
import { flushPromises, mount } from "@vue/test-utils";
import { expect, it, vi } from "vitest";

import { api } from "../../api";
import { i18n } from "../../i18n";
import CoachAttendance from "./CoachAttendance.vue";

vi.mock("../../coachQueue", async (original) => ({ ...(await original<object>()), loadQueue: () => Promise.resolve([]), storeQueue: () => Promise.resolve() }));

const person = (member_id: number, name: string, told: boolean) => ({ member_id, name, role: "participant", status: null, told });

it("marks everybody else present and who told ahead excused", async () => {
  i18n.global.locale.value = "en";
  const session = { session_id: null, schedule_id: 1, group_id: 1, group_name: "U12", day: "2026-02-03", start_time: "17:00", end_time: "18:00", place: "", note: "", cancelled: false };
  vi.spyOn(api, "post").mockImplementation((path: string) =>
    Promise.resolve(
      path.endsWith("/sessions")
        ? { items: [session] }
        : { session, group_name: "U12", editable: true, people: [person(1, "Kim", true), person(2, "Max", false)] },
    ) as never,
  );
  const start = { today: "2026-02-03", back_days: 7, groups: [{ id: 1, name: "U12" }] };
  const page = mount(CoachAttendance, { props: { auth: { token: "x" }, start } as never, global: { plugins: [i18n] } });
  await flushPromises();
  await page.findAll("button").find((b) => b.text().includes("U12"))!.trigger("click");
  await flushPromises();
  await page.findAll("button").find((b) => b.text() === "Everybody else present")!.trigger("click");
  const chosen = (name: string) => page.find(`[aria-label="${name}"] [aria-pressed="true"]`).attributes("title");
  expect([chosen("Kim"), chosen("Max")]).toEqual(["Excused", "Present"]);
});

// Walk-through of the whole app (Fable, 2026-12-22): after a save the page said "Saved." while new ticks waited for "Save".
it("says that ticks are not saved yet, and no longer that it saved", async () => {
  i18n.global.locale.value = "en";
  const session = { session_id: 5, schedule_id: null, group_id: 1, group_name: "U12", day: "2026-02-03", start_time: "17:00", end_time: "18:00", place: "", note: "", cancelled: false };
  const detail = (status: string | null) => ({ session, group_name: "U12", editable: true, people: [{ ...person(1, "Kim", false), status }] });
  vi.spyOn(api, "post").mockImplementation((path: string) =>
    Promise.resolve(path.endsWith("/sessions") ? { items: [session] } : path.endsWith("/save") ? detail("present") : detail(null)) as never);
  const start = { today: "2026-02-03", back_days: 7, groups: [{ id: 1, name: "U12" }] };
  const page = mount(CoachAttendance, { props: { auth: { token: "x" }, start } as never, global: { plugins: [i18n] } });
  await flushPromises();
  await page.findAll("button").find((b) => b.text().includes("U12"))!.trigger("click");
  await flushPromises();
  const tick = (title: string) => page.find(`[aria-label="Kim"] [title="${title}"]`).trigger("click");
  expect(page.text()).not.toContain("Unsaved changes");
  await tick("Present");
  expect(page.text()).toContain("Unsaved changes");
  await page.findAll("button").find((b) => b.text() === "Save")!.trigger("click");
  await flushPromises();
  expect(page.text()).toContain("Saved.");
  expect(page.text()).not.toContain("Unsaved changes");
  await tick("Absent");
  expect(page.text()).toContain("Unsaved changes");
  expect(page.text()).not.toContain("Saved.");
});
