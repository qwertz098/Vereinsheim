// Money: integers in the currency's minor unit on the server (cents, yen …), the major unit in fields and on screen.
// The currency and its digits come from the club's look (one currency per club); the server sends the ISO 4217 digits,
// so a currency where Intl's data differs (IQD and others) still shows what the server counts.
import { currentLocale } from "./i18n";
import { look } from "./theme";

// Shown with a sign; every other currency shows its code, as on the server (money.SYMBOLS).
const SYMBOLS = new Set(["EUR", "USD", "GBP", "JPY"]);

/** The amount for people in the language: "€12.50", "12,50 €", "¥1,250", "USD 12.50"; the Swiss franc the Swiss way
 * in every language, "CHF 1'234.50" (as the server's money.format_amount). */
export function money(minor: number, locale: string, currency = look.currency, digits = look.minor_units): string {
  const value = minor / 10 ** digits;
  if (currency === "CHF") {
    const number = new Intl.NumberFormat("en", { minimumFractionDigits: digits, maximumFractionDigits: digits })
      .format(Math.abs(value))
      .replace(/,/g, "'");
    return `CHF\u00a0${value < 0 ? "-" : ""}${number}`;
  }
  return new Intl.NumberFormat(locale, {
    style: "currency",
    currency,
    currencyDisplay: SYMBOLS.has(currency) ? "symbol" : "code",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);
}

const groupsOk = (parts: string[]) =>
  /^[1-9]\d{0,2}$/.test(parts[0] ?? "") && parts.slice(1).every((x) => /^\d{3}$/.test(x));

/** An amount as typed in minor units; null when it is no amount or has more digits than the currency. The same
 * rules as the server's money.parse: with both "," and "." the later one is the decimal mark; one mark followed by
 * exactly three digits groups thousands ("1.200" is 1200) unless the currency has three decimals; a mark that comes
 * more than once groups thousands. */
export function toMinor(text: string, digits = look.minor_units): number | null {
  const clean = text
    .replace(/^\s*(?:[A-Za-z]{3}|[€$£¥])?\s*(.*?)\s*(?:[A-Za-z]{3}|[€$£¥])?\s*$/, "$1")
    .replace(/[\s'’]/g, "")
    .replace(/[.,]–$/, "")
    .replace(/^(\d+)[.,]$/, "$1");
  if (!clean || !/^[0-9.,]+$/.test(clean)) return null;
  let whole: string;
  let frac = "";
  if (clean.includes(",") && clean.includes(".")) {
    const decimal = clean.lastIndexOf(",") > clean.lastIndexOf(".") ? "," : ".";
    const at = clean.lastIndexOf(decimal);
    if (!groupsOk(clean.slice(0, at).split(decimal === "," ? "." : ","))) return null;
    whole = clean.slice(0, at);
    frac = clean.slice(at + 1);
  } else {
    const mark = clean.includes(",") ? "," : clean.includes(".") ? "." : "";
    const parts = mark ? clean.split(mark) : [clean];
    if (parts.length > 2 || (parts.length === 2 && parts[1]?.length === 3 && digits < 3)) {
      if (!groupsOk(parts)) return null;
      whole = parts.join("");
    } else {
      whole = parts[0] ?? "";
      frac = parts[1] ?? "";
    }
  }
  whole = whole.replace(/[.,]/g, "");
  if (!/^\d+$/.test(whole) || (frac && !/^\d+$/.test(frac)) || frac.length > digits) return null;
  return Number(whole) * 10 ** digits + (frac ? Number(frac.padEnd(digits, "0")) : 0);
}

/** The amount for an input field, with the decimal mark of the language (the Swiss franc always has a point, as in
 * `money`): "12.50", "12,50", "1250" (JPY). */
export function fromMinor(minor: number, digits = look.minor_units): string {
  const text = (minor / 10 ** digits).toFixed(digits);
  return currentLocale() === "de" && look.currency !== "CHF" ? text.replace(".", ",") : text;
}
