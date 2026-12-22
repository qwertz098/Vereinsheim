// One way of asking before a step that cannot be taken back: in the page, with ConfirmBox / DeleteButton.
import { enableAutoUnmount, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import { defineComponent, h, ref } from "vue";

import ConfirmBox from "./components/ConfirmBox.vue";
import DeleteButton from "./components/DeleteButton.vue";
import { i18n } from "./i18n";

const sources = import.meta.glob<string>(["./**/*.vue", "./**/*.ts", "!./**/*.test.ts", "!./vendor/**"], { query: "?raw", import: "default", eager: true });
/** Calls of the browser's own dialogs; a function of that name must be called something else. */
const DIALOG = /(?:^|[^\w.$]|\bwindow\.)(?:confirm|alert|prompt)\(/;
// only the guard on leaving a page with unsaved input: the browser asks there itself on a reload
const GUARD = 'confirm(t("common.discardChanges"))';

enableAutoUnmount(afterEach);
const global = { plugins: [i18n] };

describe("asking in the page", () => {
  it("nowhere with the browser's dialog but on leaving unsaved input", () => {
    expect(Object.keys(sources).length).toBeGreaterThan(100);
    const calls = Object.entries(sources).flatMap(([file, text]) =>
      text.split("\n").filter((line) => DIALOG.test(line.replaceAll(GUARD, ""))).map((line) => `${file}: ${line.trim()}`));
    expect(calls, "ask with ConfirmBox or DeleteButton").toEqual([]);
    const guards = Object.entries(sources).filter(([, text]) => text.includes(GUARD)).map(([file]) => file);
    expect(guards.toSorted()).toEqual(["./views/members/MemberEdit.vue", "./views/training/unsaved.ts"]);
    for (const bad of ["if (confirm(t(x))) {", "window.confirm(x)", "  alert(1)", '@click="prompt(x)"']) expect(DIALOG.test(bad), bad).toBe(true);
  });

  it("the question takes the focus, Escape cancels and the button has it again", async () => {
    const w = mount(DeleteButton, { props: { label: "Delete plan", question: "Delete this plan?" }, global, attachTo: document.body });
    const opener = w.get("button");
    (opener.element as HTMLElement).focus();
    await opener.trigger("click");
    const box = w.get('[role="alertdialog"]');
    expect(box.text()).toContain("Delete this plan?");
    expect(document.activeElement).toBe(box.element);
    await box.trigger("keydown", { key: "Escape" });
    expect(w.find('[role="alertdialog"]').exists()).toBe(false);
    expect(document.activeElement).toBe(w.get("button").element);
    expect(w.emitted("confirm")).toBeUndefined();
    await w.get("button").trigger("click");
    await w.get('[role="alertdialog"] button').trigger("click");
    expect(w.emitted("confirm")).toHaveLength(1);
  });

  it("a question beside its button gives the focus back to that button, but does not take it from elsewhere", async () => {
    const asking = ref(false);
    const page = defineComponent(() => () => h("div", [
      h("button", { id: "first" }, "first"),
      h("button", { id: "ask", onClick: () => (asking.value = true) }, "ask"),
      h("input", { id: "other" }),
      asking.value ? h(ConfirmBox, { text: "Sure?", yes: "Yes", no: "Back", onNo: () => (asking.value = false) }) : null,
    ]));
    const w = mount(page, { global, attachTo: document.body });
    const ask = w.get<HTMLElement>("#ask");
    ask.element.focus();
    await ask.trigger("click");
    expect(w.findAll('[role="alertdialog"] button').map((b) => b.text())).toEqual(["Yes", "Back"]);
    await w.get('[role="alertdialog"]').trigger("keydown", { key: "Escape" });
    expect(document.activeElement).toBe(ask.element);
    await ask.trigger("click");
    w.get<HTMLElement>("#other").element.focus();
    asking.value = false;
    await w.vm.$nextTick();
    expect(document.activeElement).toBe(w.get("#other").element);
  });
});
