import { describe, expect, it } from "vitest";

import { onColour } from "./theme";

describe("onColour", () => {
  it("picks readable text", () => {
    expect(onColour("#ffffff")).toBe("#000000");
    expect(onColour("#000000")).toBe("#ffffff");
    expect(onColour("#1f6fd1")).toBe("#ffffff");
    expect(onColour("#ffd400")).toBe("#000000");
  });
});
