import { describe, expect, it } from "vitest";

import { cash, toMinor } from "./money";

describe("petty cash amounts", () => {
  it("reads what people type", () => {
    expect(toMinor("12,50")).toBe(1250);
    expect(toMinor(" 12.5 € ")).toBe(1250);
    expect(toMinor("CHF 3")).toBe(300);
    expect(toMinor("0,10")).toBe(10);
    expect(toMinor("-5")).toBeNull();
    expect(toMinor("1.234,50")).toBeNull(); // thousands separators are not guessed
    expect(toMinor("")).toBeNull();
  });
  it("shows the club's currency", () => {
    expect(cash(1250, "de", "EUR")).toMatch(/12,50\s€/);
    expect(cash(1250, "en", "CHF")).toContain("12.50");
    expect(cash(1250, "en", "XXQ1")).toBe("12.50 XXQ1");
  });
});
