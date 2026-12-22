// Rules that keep the pages alike: one tab bar, one row of actions, the icon set instead of characters.
import { describe, expect, it } from "vitest";

import { toWholePixel } from "./snap";

const files = import.meta.glob<string>("./**/*.vue", { query: "?raw", import: "default", eager: true });
const all = Object.entries(files);

describe("shared layout", () => {
  it("has one tab bar for the administration pages (SectionTabs)", () => {
    const own = all.filter(([path, text]) => !path.endsWith("/SectionTabs.vue") && /^\.tabs\b/m.test(text)).map(([path]) => path);
    expect(own).toEqual([]);
  });
  it("keeps table cells table cells: the row of actions is an element in the cell", () => {
    expect(all.filter(([, text]) => /<td[^>]*class="[^"]*row-actions/.test(text)).map(([path]) => path)).toEqual([]);
  });
  it("draws buttons with the icon set, not with characters", () => {
    expect(all.filter(([, text]) => />\s*[‹›×✕☰↑↓]\s*<\/button>/.test(text)).map(([path]) => path)).toEqual([]);
  });
  it("defines the box for forms opened in a list once (styles.css)", () => {
    expect(all.filter(([, text]) => /^\.inline-box \{[^}]*background/m.test(text)).map(([path]) => path)).toEqual([]);
  });
});

describe("icons on whole pixels", () => {
  it("moves by the missing fraction, at most half a device pixel", () => {
    expect(47.3 + toWholePixel(47.3, 1)).toBeCloseTo(47);
    expect(47.3 + toWholePixel(47.3, 2)).toBeCloseTo(47.5);
    expect(47.6 + toWholePixel(47.6, 1.5) - 71 / 1.5).toBeCloseTo(0);
    expect(Math.abs(toWholePixel(10, 1))).toBe(0);
  });
});
