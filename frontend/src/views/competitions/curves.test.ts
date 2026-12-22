import { expect, test } from "vitest";

import { lineScale } from "../../chartScale";
import { bestOf, curves, tickText, type Measured } from "./curves";

const row = (over: Partial<Measured>): Measured => ({
  discipline_id: 1, discipline_name: "60 m", measure: "time", unit: "", better: "lower", state: "started", value: 9000, result: "9.00",
  start_date: "2026-05-01", event_name: "Meet", via_team: false, ...over,
});

test("a line needs two own measured results of one discipline, oldest first", () => {
  const found = curves([
    row({ start_date: "2026-06-01", value: 8500 }), row({ start_date: "2026-05-01", value: 9000 }),
    row({ start_date: "2026-07-01", value: 1, via_team: true }), row({ start_date: "2026-07-02", value: 1, state: "dsq" }),
    row({ start_date: "2026-07-03", value: null }), row({ discipline_id: 2, discipline_name: "Jump" }), row({ discipline_id: null }),
  ]);
  expect(found.map((c) => [c.name, c.points.map((p) => p.value)])).toEqual([["60 m", [9000, 8500]]]);
});

test("the best is the lowest or the highest, the earliest of equals", () => {
  const items = [row({ start_date: "2026-07-01", value: 8500 }), row({ start_date: "2026-06-01", value: 8500 }), row({ value: 9000 })];
  expect(bestOf(curves(items)[0]!)).toBe(1);
  expect(bestOf(curves(items.map((i) => ({ ...i, better: "higher" })))[0]!)).toBe(0);
});

test("grid lines lie around the values, in clock steps for minutes", () => {
  for (const [min, max, clock] of [[2050, 2350, false], [1615000, 1660000, true], [8500, 8500, true], [0, 0, false], [-300, 200, false], [3, 5, false]] as const) {
    const s = lineScale(min, max, clock);
    expect(s.bottom).toBeLessThanOrEqual(min);
    expect(s.top).toBeGreaterThanOrEqual(max);
    expect(s.top).toBeGreaterThan(s.bottom);
    expect(s.ticks.length).toBeGreaterThanOrEqual(2);
    expect(s.ticks.length).toBeLessThanOrEqual(6);
  }
  expect(lineScale(1615000, 1660000, true).ticks).toEqual([1605000, 1620000, 1635000, 1650000, 1665000]);
  expect(tickText(1620000, "time", 15000, "de")).toBe("27:00");
  expect(tickText(2100, "distance", 100, "de")).toBe("2,1");
});
