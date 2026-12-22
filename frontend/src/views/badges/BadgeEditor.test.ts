// Regressions of the review of the Sports Badge (Fable, 2026-12-22); docs/testing.md maps them to the findings.
import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it } from "vitest";

import { i18n } from "../../i18n";
import BadgeEditor from "./BadgeEditor.vue";
import type { BadgeApi, Standing } from "./types";

const STANDING: Standing = {
  member_id: 1, name: "Kim Kid", age: 9, year: 2025, possible: true, areas: [], total: 4, level: "bronze",
  next_level: "silver", next_points: 4, swim: "missing", swim_until: null, swims: [], ready: false, award: null,
  awards: [], years: [],
};
const answer = () => Promise.resolve(STANDING);
const api: BadgeApi = {
  saveResult: answer, deleteResult: answer, saveSwim: answer, deleteSwim: answer, saveAward: answer, deleteAward: answer,
};
const open = () =>
  mount(BadgeEditor, { props: { standing: STANDING, api, suggestions: [], today: "2026-02-03" }, global: { plugins: [i18n] } });

describe("the editor of the Sports Badge", () => {
  beforeEach(() => {
    i18n.global.locale.value = "en";
  });

  it("offers the level the points are enough for now, and says when it is not ready", async () => {
    const box = open();
    expect(box.text()).toContain("not enough for a badge in 2025");
    await box.setProps({ standing: { ...STANDING, total: 11, level: "gold", ready: true } });
    expect(box.text()).not.toContain("not enough for a badge");
    expect(box.findAll("select").some((s) => (s.element as HTMLSelectElement).value === "gold")).toBe(true);
  });

  it("takes only days of the year that is open", async () => {
    const box = open();
    await box.findAll("button").find((b) => b.text() === i18n.global.t("badges.addResult"))!.trigger("click");
    const day = box.find('input[type="date"][min]').element as HTMLInputElement;
    expect([day.min, day.max]).toEqual(["2025-01-01", "2025-12-31"]);
  });
});
