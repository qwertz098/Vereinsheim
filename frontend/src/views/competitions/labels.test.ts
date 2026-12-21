import { describe, expect, it } from "vitest";

import { formatValue } from "./labels";

// the same cases as backend tests/test_competitions.py::test_typed_results_are_kept_exactly (rules.format_value)
describe("formatValue", () => {
  it("writes times and numbers like the server", () => {
    expect(formatValue(62350, "time", 2, "en")).toBe("1:02.35");
    expect(formatValue(62350, "time", 2, "de")).toBe("1:02,35");
    expect(formatValue(3723000, "time", 0, "en")).toBe("1:02:03");
    expect(formatValue(9870, "time", 2, "en")).toBe("9.87");
    expect(formatValue(5430, "distance", 2, "de")).toBe("5,43");
    expect(formatValue(-3500, "points", 1, "en")).toBe("-3.5");
    expect(formatValue(null, "time", 2, "en")).toBe("");
    expect(formatValue(3000, "place", 0, "en")).toBe("");
  });
});
