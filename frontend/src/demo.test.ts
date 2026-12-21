// Regression tests of the demo review (frontend part): public forms are hidden behind the "nothing real" notice,
// the banner is one line on a phone with the warranty in "More", the backup page offers no actions in the demo, and
// a normal installation never asks for the demo's state.
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";

import DemoBanner from "./components/DemoBanner.vue";
import PublicFrame from "./components/PublicFrame.vue";
import { demo, formsUnderstood } from "./demo";
import { i18n } from "./i18n";
import { look } from "./theme";
import BackupSettings from "./views/settings/BackupSettings.vue";

const INFO = { demo: true, lang: "de", last_reset: "2026-12-21T07:00:00+00:00", next_reset: null, reset_in_seconds: 0 };
let calls: string[] = [];
enableAutoUnmount(afterEach);

beforeEach(() => {
  calls = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    calls.push(url);
    return new Response(JSON.stringify(INFO), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  sessionStorage.clear();
  localStorage.clear();
  formsUnderstood.value = false;
  Object.assign(demo, { demo: false, wasReset: false });
});
afterEach(() => {
  vi.unstubAllGlobals();
  look.demo = false;
});

const Form = defineComponent({ render: () => h(PublicFrame, null, { default: () => h("form", { id: "real-form" }) }) });

describe("demo", () => {
  it("hides a public form until the visitor confirms that nothing real belongs there", async () => {
    look.demo = true;
    const page = mount(Form, { global: { plugins: [i18n] } });
    expect(page.find("#real-form").exists()).toBe(false);
    expect(page.find(".demo-forms").exists()).toBe(true);
    await page.find(".demo-forms button").trigger("click");
    expect(page.find("#real-form").exists()).toBe(true);
  });

  it("shows a public form at once outside the demo", () => {
    const page = mount(Form, { global: { plugins: [i18n] } });
    expect(page.find("#real-form").exists()).toBe(true);
  });

  it("puts the warranty notice into the expandable part after the first visit", async () => {
    localStorage.setItem("vh-demo-banner-seen", "1");
    look.demo = true;
    const banner = mount(DemoBanner, { global: { plugins: [i18n] } });
    await flushPromises();
    expect(calls.some((u) => u.includes("/public/demo"))).toBe(true);
    expect(banner.find(".demo-banner").classes()).not.toContain("expanded");
    expect(banner.find(".details .warranty").exists()).toBe(true);
    await banner.find("button.more").trigger("click");
    expect(banner.find(".demo-banner").classes()).toContain("expanded");
  });

  it("never asks for the demo's state in a normal installation", async () => {
    mount(DemoBanner, { global: { plugins: [i18n] } });
    await flushPromises();
    expect(calls).toEqual([]);
  });

  it("offers no backup actions in the demo", async () => {
    look.demo = true;
    const page = mount(BackupSettings, { global: { plugins: [i18n] } });
    await flushPromises();
    expect(page.findAll("button")).toHaveLength(0);
    expect(page.text()).toContain(i18n.global.t("backup.demo.text"));
    expect(calls).toEqual([]);
  });
});
