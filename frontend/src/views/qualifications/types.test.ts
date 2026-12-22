import { describe, expect, it } from "vitest";

import { coachingMark, personId, proofName } from "./types";

describe("qualifications", () => {
  it("takes only a number in the address as a person (review 20)", () => {
    expect(personId("17")).toBe(17);
    for (const value of ["abc", "", "1.5", "-3", "0", undefined, null, ["1", "2"]]) expect(personId(value)).toBeNull();
  });
  it("names the proof that is held, or else the one that is needed (review 8)", () => {
    expect(proofName({ kind: "declaration", needed: "certificate" })).toBe("declaration");
    expect(proofName({ kind: "certificate", needed: "declaration" })).toBe("certificate");
    expect(proofName({ kind: "", needed: "declaration" })).toBe("declaration");
    expect(proofName({ kind: "", needed: "certificate" })).toBe("certificate");
  });
  it("marks a kind whose coaching tick its group does not tell (review 21)", () => {
    expect(coachingMark({ kind: "licence", coaching: true })).toBeNull();
    expect(coachingMark({ kind: "licence", coaching: false })).toBe("notCoaching");
    expect(coachingMark({ kind: "other", coaching: true })).toBe("coachingShort");
    expect(coachingMark({ kind: "other", coaching: false })).toBeNull();
  });
});
