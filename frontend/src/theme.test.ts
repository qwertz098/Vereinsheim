import { describe, expect, it } from "vitest";

import { contrast, onColour, readable } from "./colour";

describe("colours", () => {
  it("picks readable text on a colour", () => {
    expect(onColour("#ffffff")).toBe("#000000");
    expect(onColour("#000000")).toBe("#ffffff");
    expect(onColour("#1f6fd1")).toBe("#ffffff");
    expect(onColour("#ffd400")).toBe("#000000");
  });

  it("darkens a light club colour until links read on white", () => {
    const link = readable("#ffd400", "#ffffff", "#1b2330");
    expect(contrast(link, "#ffffff")).toBeGreaterThanOrEqual(4.5);
    expect(readable("#1f6fd1", "#ffffff", "#1b2330")).toBe("#1f6fd1");
  });

  it("lightens a dark club colour on a dark panel", () => {
    expect(contrast(readable("#001040", "#1b212b", "#e3e8ef"), "#1b212b")).toBeGreaterThanOrEqual(4.5);
  });
});
