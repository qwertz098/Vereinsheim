import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { nextTick } from "vue";

import { i18n } from "../i18n";
import ErrorNote from "./ErrorNote.vue";

describe("the error of a form", () => {
  it("goes when the browser stops the next try at a field, and comes back with the next answer", async () => {
    const form = document.createElement("form");
    document.body.append(form);
    const w = mount(ErrorNote, { props: { error: new Error("no") }, global: { plugins: [i18n] }, attachTo: form });
    expect(w.find("[role=alert]").exists()).toBe(true);
    const field = document.createElement("input");
    field.required = true;
    document.body.append(field);
    field.checkValidity(); // of another form
    await nextTick();
    expect(w.find("[role=alert]").exists()).toBe(true);
    form.append(field);
    field.checkValidity(); // what a submit does first
    await nextTick();
    expect(w.find("[role=alert]").exists()).toBe(false);
    await w.setProps({ error: new Error("again") });
    expect(w.find("[role=alert]").exists()).toBe(true);
    w.unmount();
    form.remove();
  });
});
