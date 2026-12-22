import { afterEach, expect, it } from "vitest";

import { look } from "../../theme";
import { TOOLS } from "./tools";

const texts = (step: string) => TOOLS[step]!.links!.map((l) => l.text);

afterEach(() => {
  look.local = false;
});

it("the desktop app offers no imprint, although the look arrives after this file is read", () => {
  expect(texts("setup.legal")).toContain("guides.links.imprint");
  look.local = true;
  expect(texts("setup.legal")).toEqual(["guides.links.privacy"]);
  expect(texts("board_change.papers")).toEqual(["guides.links.letterhead", "guides.links.privacy"]);
});
