// Fields and notes every page uses.
import { mount } from "@vue/test-utils";
import { nextTick } from "vue";
import { afterEach, expect, it, vi } from "vitest";

import { i18n } from "../i18n";
import ErrorNote from "./ErrorNote.vue";
import SearchSelect from "./SearchSelect.vue";

const global = { plugins: [i18n] };
afterEach(() => vi.restoreAllMocks());

it("a choice field opens again when it is clicked after choosing, though it never lost the focus", async () => {
  const field = mount(SearchSelect, { props: { options: [{ id: 1, label: "Turnen" }, { id: 2, label: "Schach" }], modelValue: null }, global });
  await field.get("input").trigger("focus");
  await field.findAll('[role="option"]')[0]?.trigger("mousedown");
  expect(field.find('[role="listbox"]').exists()).toBe(false);
  await field.get("input").trigger("click");
  expect(field.find('[role="listbox"]').exists()).toBe(true);
});

it("an error comes into sight when the button pressed is far below it, and stays put when it is in sight", async () => {
  const scroll = vi.fn();
  Element.prototype.scrollIntoView = scroll;
  const note = mount(ErrorNote, { props: { error: null as unknown }, global, attachTo: document.body });
  let top = 100;
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(() => ({ top, bottom: top + 40, left: 0, right: 0, width: 0, height: 40, x: 0, y: top, toJSON: () => ({}) }));
  await note.setProps({ error: new Error("a") });
  await nextTick();
  expect(scroll).not.toHaveBeenCalled();
  top = -900;
  await note.setProps({ error: new Error("b") });
  await nextTick();
  expect(scroll).toHaveBeenCalledOnce();
  note.unmount();
});
