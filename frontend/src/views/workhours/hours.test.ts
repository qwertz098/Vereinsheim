import { describe, expect, it } from "vitest";

import { hm, parseHours, shiftMinutes } from "./hours";

describe("hours", () => {
  it("shows minutes as h:mm", () => {
    expect(hm(0)).toBe("0:00");
    expect(hm(605)).toBe("10:05");
    expect(hm(-90)).toBe("-1:30");
  });
  it("reads typed hours in every way", () => {
    expect(parseHours("2")).toBe(120);
    expect(parseHours("1,5")).toBe(90);
    expect(parseHours("1.25")).toBe(75);
    expect(parseHours("1:30")).toBe(90);
    expect(parseHours("1:75")).toBeNull();
    expect(parseHours("abc")).toBeNull();
    expect(parseHours("")).toBeNull();
  });
  it("knows the length of a shift, also past midnight", () => {
    expect(shiftMinutes("12:00", "15:30")).toBe(210);
    expect(shiftMinutes("22:00", "02:00")).toBe(240);
    expect(shiftMinutes("10:00", "10:00")).toBe(1440);
  });
});
