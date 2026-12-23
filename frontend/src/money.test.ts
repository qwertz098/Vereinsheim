import { describe, expect, it } from "vitest";

import { i18n } from "./i18n";
import { fromMinor, money, toMinor } from "./money";

describe("money", () => {
  it("reads amounts as typed", () => {
    expect(toMinor("12,50", 2)).toBe(1250);
    expect(toMinor("12.5", 2)).toBe(1250);
    expect(toMinor(" 60 € ", 2)).toBe(6000);
    expect(toMinor("1.234,50", 2)).toBe(123450);
    expect(toMinor("1,234.50", 2)).toBe(123450);
    expect(toMinor("1,234", 2)).toBe(123400);
    // one mark and exactly three digits: thousands (as on the server, money.parse)
    expect(toMinor("1.200", 2)).toBe(120000);
    expect(toMinor("12.505", 2)).toBe(1250500);
    expect(toMinor("1.234.567", 2)).toBe(123456700);
    expect(toMinor("12.34.5", 2)).toBeNull();
    expect(toMinor("CHF 120.–", 2)).toBe(12000);
    expect(toMinor("1'234.50", 2)).toBe(123450);
    expect(toMinor("CHF 25", 2)).toBe(2500);
    expect(toMinor("-5", 2)).toBeNull();
    expect(toMinor("12.3456", 2)).toBeNull();
    expect(toMinor("abc", 2)).toBeNull();
    expect(toMinor("1e3", 2)).toBeNull();
    expect(toMinor("0.125", 2)).toBeNull();
  });
  it("knows currencies without and with three digits", () => {
    expect(toMinor("1250", 0)).toBe(1250);
    expect(toMinor("12.5", 0)).toBeNull();
    expect(toMinor("1.250", 3)).toBe(1250);
    expect(fromMinor(1250, 0)).toBe("1250");
    expect(fromMinor(1250, 3)).toBe("1.250");
    expect(fromMinor(1250, 2)).toBe("12.50");
    i18n.global.locale.value = "de"; // as amounts are shown beside it
    expect(fromMinor(1250, 2)).toBe("12,50");
    expect(toMinor(fromMinor(123456, 2))).toBe(123456);
    i18n.global.locale.value = "en";
  });
  it("shows the club's currency in the language", () => {
    expect(money(1250, "de", "EUR", 2)).toMatch(/12,50\s€/);
    expect(money(1250, "en", "EUR", 2)).toBe("€12.50");
    // the Swiss franc the Swiss way in every language (as the server)
    expect(money(123450, "en", "CHF", 2)).toBe("CHF\u00a01'234.50");
    expect(money(123450, "de", "CHF", 2)).toBe("CHF\u00a01'234.50");
    expect(money(-1250, "de", "CHF", 2)).toBe("CHF\u00a0-12.50");
    // codes without a sign of the server's are shown as code, as there
    expect(money(1250, "en", "INR", 2)).toMatch(/^INR\s12\.50$/);
    expect(money(123450, "de", "SEK", 2)).toMatch(/^1\.234,50\sSEK$/);
    expect(money(1250, "en", "JPY", 0)).toBe("¥1,250");
    expect(money(1250, "en", "USD", 2)).toBe("$12.50");
    expect(money(1250, "en", "GBP", 2)).toBe("£12.50");
  });
});
