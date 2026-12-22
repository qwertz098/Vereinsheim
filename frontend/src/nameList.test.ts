import { describe, expect, it } from "vitest";
import { nextTick, ref } from "vue";

import { useNameList } from "./nameList";

const NAMES: Record<string, Record<string, string>> = { de: { warmup: "Aufwärmen", game: "Spiel" }, en: { warmup: "Warm-up", game: "Game" } };

describe("a list of names in a field", () => {
  const locale = ref("de");
  const make = () => useNameList(["warmup", "game"], (v) => NAMES[locale.value]?.[v] ?? v, locale);

  it("shows the shipped names in the reader's language and stores their keys", () => {
    locale.value = "de";
    const list = make();
    list.show(["warmup", "Fangspiele", "game"]);
    expect(list.text.value).toBe("Aufwärmen\nFangspiele\nSpiel");
    list.text.value = "spiel\n\n Aufwärmen \nEigenes\nEigenes";
    expect(list.values()).toEqual(["game", "warmup", "Eigenes"]);
  });
  it("keeps what is typed when the language changes", async () => {
    locale.value = "de";
    const list = make();
    list.show(["warmup"]);
    list.text.value += "\nEigenes";
    locale.value = "en";
    await nextTick();
    expect(list.text.value).toBe("Warm-up\nEigenes");
    expect(list.values()).toEqual(["warmup", "Eigenes"]);
  });
});
