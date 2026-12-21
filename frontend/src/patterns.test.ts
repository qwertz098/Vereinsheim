// Browsers compile an input's `pattern` with the "v" flag (unicodeSets), which refuses unescaped ( ) / - | in a
// character class. An invalid pattern is ignored (no check at all) and logs an error, so each must compile.
import { describe, expect, it } from "vitest";

import { EMAIL_PATTERN, PHONE_PATTERN } from "./publicLink";

// every component's source, as text
const sources = import.meta.glob<string>("./**/*.vue", { query: "?raw", import: "default", eager: true });

const valid = (pattern: string): boolean => {
  try {
    return new RegExp(`^(?:${pattern})$`, "v").flags.includes("v");
  } catch {
    return false;
  }
};

describe("input patterns", () => {
  it("compile as browsers compile them", () => {
    const found = Object.entries(sources).flatMap(([file, text]) =>
      [...text.matchAll(/\spattern="([^"]+)"/g)].map((m) => [file, m[1] ?? ""] as const));
    expect(found.length).toBeGreaterThan(3);
    for (const [file, pattern] of [...found, ["publicLink.ts", PHONE_PATTERN], ["publicLink.ts", EMAIL_PATTERN]]) {
      expect(valid(pattern), `${file}: ${pattern}`).toBe(true);
    }
  });

  it("still check what they should", () => {
    const phone = new RegExp(`^(?:${PHONE_PATTERN})$`, "v");
    expect(phone.test("+49 (0)170 123-45/6")).toBe(true);
    expect(phone.test("0170 abc")).toBe(false);
  });
});
