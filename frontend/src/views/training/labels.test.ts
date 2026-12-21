import { describe, expect, it } from "vitest";

import { addDays, byPhase, monday } from "./labels";

describe("training labels", () => {
  it("finds the Monday of a week, also across the turn of a year and summer time", () => {
    expect(monday("2026-12-24")).toBe("2026-12-21");
    expect(monday("2026-12-21")).toBe("2026-12-21");
    expect(monday("2027-01-03")).toBe("2026-12-28");
    expect(monday("2026-10-25")).toBe("2026-10-19");
    expect(addDays("2026-10-19", 7)).toBe("2026-10-26");
  });
  it("orders items by the phases of the settings, others after them", () => {
    const items = [{ phase: "main" }, { phase: "x" }, { phase: "warmup" }, { phase: "main" }];
    expect(byPhase(items, ["warmup", "main", "cooldown"]).map((g) => [g.phase, g.items.length])).toEqual([["warmup", 1], ["main", 2], ["x", 1]]);
  });
});
