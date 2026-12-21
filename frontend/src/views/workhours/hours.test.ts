import { describe, expect, it } from "vitest";

import { hm, parseHours } from "./hours";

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
});
