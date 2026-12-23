import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import { i18n } from "../i18n";
import SectionTabs from "./SectionTabs.vue";

describe("SectionTabs", () => {
  it("shows a tab that is in no group too, and names each group for a screen reader", () => {
    const w = mount(SectionTabs, {
      props: { page: "settings", tabs: ["club", "account", "brandNew"], active: "club", groups: [{ name: "club", tabs: ["club"] }, { name: "security", tabs: ["account"] }, { name: "empty", tabs: ["gone"] }] },
      global: { plugins: [i18n], stubs: { RouterLink: { template: "<a><slot /></a>" } } },
    });
    expect(w.findAll("a")).toHaveLength(3);
    const groups = w.findAll("[role=group]");
    expect(groups).toHaveLength(2);
    for (const g of groups) expect(w.find(`#${g.attributes("aria-labelledby")}`).exists()).toBe(true);
  });
});
