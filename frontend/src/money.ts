// Money: integers in the currency's minor unit on the server (cents, yen …), the major unit in fields and on screen.
// The currency and its digits come from the club's look (one currency per club); the server sends the ISO 4217 digits,
// so a currency where Intl's data differs (IQD and others) still shows what the server counts.
import { look } from "./theme";

/** The amount for people in the language: "€12.50", "CHF 12.50", "12,50 €", "¥1,250". */
export function money(minor: number, locale: string, currency = look.currency, digits = look.minor_units): string {
  return new Intl.NumberFormat(locale, {
    style: "currency",
    currency,
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(minor / 10 ** digits);
}

/** "12,50", "12.50", "12" or "1.200,50" as minor units; null when it is no amount or has more digits than the
 * currency. */
export function toMinor(text: string, digits = look.minor_units): number | null {
  let clean = text.trim().replace(/[\s\u00a0'’]|[A-Za-z€$£¥]/g, "");
  if (clean.includes(",") && clean.includes(".")) {
    clean = clean.lastIndexOf(",") > clean.lastIndexOf(".") ? clean.replace(/\./g, "").replace(",", ".") : clean.replace(/,/g, "");
  } else if (/^\d{1,3}(,\d{3})+$/.test(clean) && digits !== 3) {
    clean = clean.replace(/,/g, "");
  } else {
    clean = clean.replace(",", ".");
  }
  const pattern = digits > 0 ? new RegExp(`^\\d+(\\.\\d{1,${digits}})?$`) : /^\d+$/;
  if (!pattern.test(clean)) return null;
  const [whole = "0", frac = ""] = clean.split(".");
  return Number(whole) * 10 ** digits + Number(frac.padEnd(digits, "0") || "0");
}

/** The amount for an input field: "12.50", "1250" (JPY). */
export function fromMinor(minor: number, digits = look.minor_units): string {
  return (minor / 10 ** digits).toFixed(digits);
}
