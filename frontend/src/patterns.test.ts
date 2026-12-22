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

// What the server refuses by a pattern, the browser says at the field: otherwise the person reads the server's
// regular expression in the error.
describe("patterns at the field", () => {
  const inputs = Object.entries(sources).flatMap(([file, text]) => (text.match(/<input\b[^>]*>/g) ?? []).map((tag) => ({ file, tag })));

  it("every phone field says which characters a number may have", () => {
    const phones = inputs.filter(({ tag }) => tag.includes('type="tel"'));
    expect(phones.length).toBeGreaterThanOrEqual(5);
    expect(phones.filter(({ tag }) => !tag.includes(':pattern="PHONE_PATTERN"') || !tag.includes(":title=")).map(({ file }) => file)).toEqual([]);
  });

  it("the member forms check the e-mail address and the mandate reference as the server does", () => {
    const members = inputs.filter(({ file }) => file.endsWith("/MemberEdit.vue") || file.endsWith("/PeopleForm.vue"));
    const mails = members.filter(({ tag }) => tag.includes('type="email"'));
    expect(mails.length).toBe(3);
    expect(mails.every(({ tag }) => tag.includes(':pattern="EMAIL_PATTERN"'))).toBe(true);
    const ref = members.find(({ tag }) => tag.includes('v-model="form.mandate_ref"'))?.tag ?? "";
    const check = new RegExp(`^(?:${/pattern="([^"]+)"/.exec(ref)?.[1] ?? ""})$`, "v");
    expect(check.test("TSV-0042/1")).toBe(true);
    for (const bad of ["AB 1", "Müller-1", "a_b"]) expect(check.test(bad), bad).toBe(false);
    expect(new RegExp(`^(?:${EMAIL_PATTERN})$`, "v").test("a@b")).toBe(false);
  });
});
