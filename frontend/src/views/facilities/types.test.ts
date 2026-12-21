import { describe, expect, it } from "vitest";

import { addDays, daysBetween, mondayOf, onDay, type Slot } from "./types";

describe("days of the halls' calendar", () => {
  it("counts calendar days across the change to summer time and leap days", () => {
    expect(addDays("2027-03-27", 2)).toBe("2027-03-29");
    expect(addDays("2028-02-28", 1)).toBe("2028-02-29");
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2027-01-01", -1)).toBe("2026-12-31");
  });
  it("finds the Monday of a week", () => {
    expect(mondayOf("2026-12-21")).toBe("2026-12-21");
    expect(mondayOf("2026-12-27")).toBe("2026-12-21");
    expect(mondayOf("2027-01-01")).toBe("2026-12-28");
  });
  it("lists days and closures that span them", () => {
    expect(daysBetween("2027-02-27", "2027-03-02")).toEqual(["2027-02-27", "2027-02-28", "2027-03-01", "2027-03-02"]);
    const closure = { day: "2027-03-01", end_day: "2027-03-03" } as Slot;
    expect(onDay(closure, "2027-03-02")).toBe(true);
    expect(onDay(closure, "2027-03-04")).toBe(false);
  });
});
