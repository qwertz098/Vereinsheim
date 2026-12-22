// Regressions of the review of the training plan (Fable, 2026-12-21); docs/testing.md maps them to the findings.
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError } from "../../api";
import { i18n } from "../../i18n";
import { photoForUpload } from "../../site/resize";
import CoachTraining from "../coach/CoachTraining.vue";
import ExercisesTab from "./ExercisesTab.vue";
import ItemsEditor from "./ItemsEditor.vue";
import { insertPart, movePart, neighbour, setPhase } from "./parts";
import PlanEditor from "./PlanEditor.vue";
import StatsTab from "./StatsTab.vue";
import type { ItemInput, Plan, PlanApi } from "./types";

vi.mock("../../site/resize", () => ({ photoForUpload: vi.fn() }));
vi.mock("vue-router", async (original) => ({ ...(await original<object>()), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }));

enableAutoUnmount(afterEach);
beforeEach(() => {
  i18n.global.locale.value = "en";
});
afterEach(() => {
  vi.restoreAllMocks();
});
const global = { plugins: [i18n] };
const PHASES = ["warmup", "main", "cooldown"];
const part = (phase: string, title: string): ItemInput => ({ phase, title, exercise_id: null, minutes: 10, note: "" });
const shown = (items: ItemInput[]) => items.map((i) => `${i.phase}:${i.title}`).join(" ");
const PLAN: Plan = {
  id: 7, group_id: 1, group_name: "U12", day: "2026-12-21", schedule_id: 3, session_id: null, start_time: "17:00", end_time: "18:30", place: "", session_minutes: 90,
  cancelled: false, linked: true, note: "", coach_member_id: null, coach_name: "", leaders: [], minutes: 30, reported: false, rating: null, feedback_note: "",
  feedback_worked: "", feedback_at: null, feedback_link: null, answers: { count: 2, needed: 5, shown: false, average: null, comments: [] }, cycles: [], slot_template_id: null, shared: false, can_share: false,
  items: [{ id: 11, phase: "main", exercise_id: null, title: "Game", minutes: 30, done_minutes: null, note: "", category: "", intensity: "", exercise_active: true }],
};

describe("the parts of a plan (18: phases)", () => {
  const items = [part("warmup", "a"), part("main", "b"), part("main", "c"), part("cooldown", "d")];
  it("adds to the end of the phase", () => {
    expect(shown(insertPart(items, part("warmup", "x"), PHASES))).toBe("warmup:a warmup:x main:b main:c cooldown:d");
    expect(shown(insertPart([part("main", "b")], part("warmup", "x"), PHASES))).toBe("warmup:x main:b");
  });
  it("moves only inside the phase", () => {
    expect(neighbour(items, 1, -1)).toBe(-1);
    expect(movePart(items, 1, -1)).toBe(items);
    expect(shown(movePart(items, 1, 1))).toBe("warmup:a main:c main:b cooldown:d");
  });
  it("changes a part's phase and puts it to the end of the new one", async () => {
    expect(shown(setPhase(items, 2, "warmup", PHASES))).toBe("warmup:a warmup:c main:b cooldown:d");
    const editor = mount(ItemsEditor, { props: { items, phases: PHASES, search: async () => [] }, global });
    expect(editor.get('[aria-label="Move “b” up"]').attributes("disabled")).toBeDefined();
    await editor.get('[aria-label="Phase of “b”"]').setValue("cooldown");
    expect(shown(editor.emitted<[ItemInput[]]>("update:items")?.[0]?.[0] ?? [])).toBe("warmup:a main:c cooldown:d cooldown:b");
  });
});

it("says when the exercise search failed (20)", async () => {
  const search = vi.fn().mockRejectedValue(new ApiError(429, "slow", "Too many requests."));
  const editor = mount(ItemsEditor, { props: { items: [], phases: PHASES, search }, global });
  await editor.get("input[type=search]").trigger("focus");
  await flushPromises();
  expect(editor.text()).toContain("Too many requests.");
});

const props = (feedback = vi.fn()) => ({
  plan: PLAN, phases: PHASES, templates: [], today: "2026-12-21", participantFeedback: true, feedbackWho: "both", feedbackMinAge: 14,
  api: { feedback } as unknown as PlanApi,
});
describe("the plan editor", () => {
  it("sends whole minutes (30)", async () => {
    const feedback = vi.fn().mockResolvedValue(PLAN);
    const editor = mount(PlanEditor, { props: props(feedback), global });
    await editor.get(".done input").setValue("12.5");
    await editor.findAll("button").find((b) => b.text() === "Save feedback")?.trigger("click");
    expect(feedback.mock.calls[0]?.[1]).toMatchObject({ done: [{ item_id: 11, done_minutes: 13 }] });
    const parts = mount(ItemsEditor, { props: { items: [part("main", "b")], phases: PHASES, search: async () => [] }, global });
    await parts.get("input[type=number]").setValue("7.5");
    expect(parts.emitted<[ItemInput[]]>("update:items")?.[0]?.[0][0]?.minutes).toBe(8);
  });
  it("names the number of answers they are shown from (27)", () => {
    expect(mount(PlanEditor, { props: props(), global }).text()).toContain("2 answers so far: shown from 5 answers on.");
  });
  it("offers the participants' link only from the session's day on (10)", () => {
    expect(mount(PlanEditor, { props: props(), global }).text()).toContain("Ask the participants");
    expect(mount(PlanEditor, { props: { ...props(), today: "2026-12-20" }, global }).text()).not.toContain("Ask the participants");
  });
});

describe("the exercise library", () => {
  const exercise = { id: 5, title: "Arch", description: "", description_html: "", minutes: 10, intensity: "", equipment: "", min_age: null, max_age: null, category: "Old one", tags: [], links: [],
    department_id: null, department_name: "", discipline_id: null, discipline_name: "", picture: false, picture_version: 0, active: true, used: 0 };
  async function library() {
    vi.spyOn(api, "get").mockImplementation((async (path: string) => {
      if (path === "/training/settings") return { categories: ["warmup"] };
      if (path === "/training/exercises") return { items: [exercise], tags: [], categories: ["Old one", "warmup"] };
      return path === "/training/exercises/5" ? exercise : { items: [] };
    }) as typeof api.get);
    const tab = mount(ExercisesTab, { global });
    await flushPromises();
    return tab;
  }
  it("makes a picture smaller before it is sent (15)", async () => {
    vi.mocked(photoForUpload).mockResolvedValue("data:image/jpeg;base64,small");
    const post = vi.spyOn(api, "post").mockResolvedValue(exercise);
    const tab = await library();
    await tab.findAll("button").find((b) => b.text() === "New exercise")?.trigger("click");
    const input = tab.get<HTMLInputElement>("input[type=file]");
    const file = new File(["x"], "big.png", { type: "image/png" });
    Object.defineProperty(input.element, "files", { value: [file] });
    await input.trigger("change");
    await flushPromises();
    expect(photoForUpload).toHaveBeenCalledWith(file);
    await tab.get("form").trigger("submit");
    expect(post.mock.calls[0]?.[1]).toMatchObject({ picture: "data:image/jpeg;base64,small" });
  });
  it("keeps a category that is no longer in the settings (31)", async () => {
    const tab = await library();
    expect(tab.findAll("select")[0]?.text()).toContain("Old one");
    await tab.get('[aria-label="Change “Arch”"]').trigger("click");
    await flushPromises();
    expect(tab.get<HTMLSelectElement>("form select").element.value).toBe("Old one");
  });
  it("asks before an exercise is deleted (8)", async () => {
    const del = vi.spyOn(api, "del").mockResolvedValue({});
    const tab = await library();
    await tab.get('[aria-label="Change “Arch”"]').trigger("click");
    await flushPromises();
    const press = () => tab.findAll("button").find((b) => b.text() === "Delete exercise")?.trigger("click");
    await press();
    expect(tab.text()).toContain("Delete this exercise with its picture?");
    expect(del).not.toHaveBeenCalled();
    await press();
    expect(del).toHaveBeenCalled();
  });
});

it("limits the coach's free time to the club's days, and a new day keeps an open plan (9, 19)", async () => {
  const listing = { items: [], templates: [], phases: PHASES, days_back: 7, days_ahead: 14, participant_feedback: false, feedback_who: "both", feedback_min_age: 14 };
  const post = vi.spyOn(api, "post").mockResolvedValue(listing);
  const start = { today: "2026-12-21", groups: [{ id: 1, name: "U12" }] };
  const page = mount(CoachTraining, { props: { auth: { token: "t", pin: "" }, start } as never, global });
  await flushPromises();
  await page.findAll("button").find((b) => b.text() === "Plan another time")?.trigger("click");
  expect(page.get("input[type=date]").attributes()).toMatchObject({ min: "2026-12-14", max: "2027-01-04" });
  await page.get("form").trigger("submit");
  await page.get("textarea").setValue("typed");
  const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
  await page.get("button.link").trigger("click");
  expect(ask).toHaveBeenCalledOnce();
  await page.setProps({ start: { ...start, today: "2026-12-22" } } as never);
  await flushPromises();
  expect(page.get<HTMLTextAreaElement>("textarea").element.value).toBe("typed");
  expect(post).toHaveBeenCalledOnce();
});

it("names months in the reader's language (28)", async () => {
  i18n.global.locale.value = "de";
  const month = { month: "2026-12", plans: 1, reported: 0, planned: 10, done: 0, rating: null, ratings: 0, participants: null, answers: 0 };
  vi.spyOn(api, "get").mockImplementation((async (path: string) => (path === "/training/statistics"
    ? { plans: 1, not_held: 0, reported: 0, planned: 10, planned_reported: 0, done: 0, attendance: true, categories: [], tags: [], phases: [], months: [month], groups: [], coaches: [] }
    : { items: [], groups_without_department: [] })) as typeof api.get);
  const tab = mount(StatsTab, { global });
  await flushPromises();
  expect(tab.text()).toContain("Dezember 2026");
});
