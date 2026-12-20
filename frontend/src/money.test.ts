import { describe, expect, it } from "vitest";

import { euros, toCents } from "./money";

describe("money", () => {
  it("reads amounts as typed", () => {
    expect(toCents("12,50")).toBe(1250);
    expect(toCents("12.5")).toBe(1250);
    expect(toCents(" 60 € ")).toBe(6000);
    expect(toCents("1,234.00")).toBeNull();
    expect(toCents("-5")).toBeNull();
  });
  it("shows euros in the language", () => {
    expect(euros(1250, "de")).toMatch(/12,50/);
    expect(euros(1250, "en")).toMatch(/12\.50/);
  });
});
