import { describe, expect, it } from "vitest";

import { sameName } from "./names";

describe("sameName", () => {
  it("ignores case, accents and spaces", () => {
    expect(sameName("  zoe   MÜLLER ", "Zoë Müller")).toBe(true);
    expect(sameName("Zoë Müller", "Zoë Müller")).toBe(true);
  });
  it("reads ß as ss, like the server", () => {
    expect(sameName("Klaus Strauss", "Klaus Strauß")).toBe(true);
    expect(sameName("KLAUS STRAUSS", "Klaus Strauß")).toBe(true);
    expect(sameName("ÉLODIE", "Elodie")).toBe(true);
  });
  it("needs the whole name", () => {
    expect(sameName("Zoë", "Zoë Müller")).toBe(false);
    expect(sameName("", "")).toBe(false);
    expect(sameName("Zoe Mueller", "Zoë Müller")).toBe(false); // the server does not read ü as ue either
  });
});
