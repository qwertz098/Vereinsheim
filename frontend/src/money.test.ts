import { describe, expect, it } from "vitest";

import { fromMinor, money, toMinor } from "./money";

describe("money", () => {
  it("reads amounts as typed", () => {
    expect(toMinor("12,50", 2)).toBe(1250);
    expect(toMinor("12.5", 2)).toBe(1250);
    expect(toMinor(" 60 € ", 2)).toBe(6000);
    expect(toMinor("1.234,50", 2)).toBe(123450);
    expect(toMinor("1,234.50", 2)).toBe(123450);
    expect(toMinor("1,234", 2)).toBe(123400);
    expect(toMinor("CHF 25", 2)).toBe(2500);
    expect(toMinor("-5", 2)).toBeNull();
    expect(toMinor("12.345", 2)).toBeNull();
    expect(toMinor("abc", 2)).toBeNull();
  });
  it("knows currencies without and with three digits", () => {
    expect(toMinor("1250", 0)).toBe(1250);
    expect(toMinor("12.5", 0)).toBeNull();
    expect(toMinor("1.250", 3)).toBe(1250);
    expect(fromMinor(1250, 0)).toBe("1250");
    expect(fromMinor(1250, 3)).toBe("1.250");
    expect(fromMinor(1250, 2)).toBe("12.50");
  });
  it("shows the club's currency in the language", () => {
    expect(money(1250, "de", "EUR", 2)).toMatch(/12,50\s€/);
    expect(money(1250, "en", "EUR", 2)).toBe("€12.50");
    expect(money(1250, "en", "CHF", 2)).toMatch(/^CHF\s12\.50$/);
    expect(money(1250, "de", "CHF", 2)).toMatch(/12,50\sCHF/);
    expect(money(1250, "en", "JPY", 0)).toBe("¥1,250");
    expect(money(1250, "en", "USD", 2)).toBe("$12.50");
    expect(money(1250, "en", "GBP", 2)).toBe("£12.50");
  });
});
